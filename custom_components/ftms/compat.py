"""Bluetooth compatibility for write-only control points and UREVO E1L."""

import logging

from bleak.uuids import normalize_uuid_str
from pyftms import TrainingStatusCode
from pyftms.client import client as ftms_client
from pyftms.client.backends.event import UpdateEvent
from pyftms.client.const import CONTROL_POINT_UUID, TREADMILL_DATA_UUID


_LOGGER = logging.getLogger(__name__)


class CompatibleBleakClient(ftms_client.BleakClient):
    """Discover the UREVO service and select the supported control write mode."""

    def __init__(self, *args, services=None, **kwargs):
        if services is not None:
            services = [*services, normalize_uuid_str("fff0")]
        super().__init__(*args, services=services, **kwargs)

    async def write_gatt_char(self, char_specifier, data, response=None):
        if char_specifier == CONTROL_POINT_UUID and response is True:
            characteristic = self.services.get_characteristic(CONTROL_POINT_UUID)
            if characteristic is not None:
                properties = characteristic.properties
                if "write" not in properties and "write-without-response" in properties:
                    response = False

        await super().write_gatt_char(char_specifier, data, response=response)



class CompatibleDataUpdater(ftms_client.DataUpdater):
    """Subscribe to the URTM041 proprietary status stream when available."""

    async def subscribe(self, cli, uuid):
        self._urevo_previous = {}
        await super().subscribe(cli, uuid)
        if uuid != TREADMILL_DATA_UUID:
            return

        notify = cli.services.get_characteristic("fff1")
        write = cli.services.get_characteristic("fff2")
        if notify is None or write is None:
            return
        if cli.services.get_characteristic("2a24") is None:
            return

        model = await cli.read_gatt_char("2a24")
        if model.decode(errors="replace").strip("\x00 ") != "URTM041":
            return

        await cli.start_notify(notify, self._on_urevo_status)
        # URTM041 status-stream request from the device captures at
        # https://github.com/blak3r/treadspan/tree/main/protocol-analysis/urevo-E1L.
        await cli.write_gatt_char(
            write, bytes.fromhex("02510b03"), response="write" in write.properties
        )
        _LOGGER.debug("Requested UREVO status stream")

    def _on_urevo_status(self, characteristic, data):
        # URTM041 frame layout and checksum, documented at
        # https://github.com/marcuspuchalla/trot/blob/main/crates/trot-core/src/drivers/urevo.rs.
        # Wire units are tenths of mph and hundredths of a mile.
        if len(data) < 6 or data[:2] != b"\x02\x51" or data[-1] != 3:
            return
        if ((sum(data[:-2]) & 0xFF) ^ 0x5A) != data[-2]:
            return

        status = data[2]
        training_status = {
            0x00: TrainingStatusCode.IDLE,
            0x01: TrainingStatusCode.POST_WORKOUT,
            0x02: TrainingStatusCode.PRE_WORKOUT,
            0x03: TrainingStatusCode.MANUAL_MODE,
            0x04: TrainingStatusCode.COOL_DOWN,
            0x06: TrainingStatusCode.IDLE,
            0x0A: TrainingStatusCode.IDLE,
        }.get(status, TrainingStatusCode.OTHER)
        update = {"training_status": training_status}

        if len(data) >= 15:
            update.update({
                "speed_instant": round(
                    int.from_bytes(data[3:5], "little") * 0.1609344, 2
                ),
                "time_elapsed": int.from_bytes(data[5:7], "little"),
                "distance_total": round(int.from_bytes(data[7:9], "little") * 16.09344),
                "step_count": int.from_bytes(data[11:13], "little"),
            })
        elif status in (0x00, 0x01, 0x06, 0x0A):
            update["speed_instant"] = 0.0

        # The original updater suppresses duplicate values and we do the same.
        changed = {
            key: value
            for key, value in update.items()
            if self._urevo_previous.get(key) != value
        }
        if changed:
            self._urevo_previous.update(changed)
            self._cb(UpdateEvent(event_id="update", event_data=changed))


def install_compatibility_patch():
    """Use the compatible client only for connections created by pyftms."""
    ftms_client.BleakClient = CompatibleBleakClient
    ftms_client.DataUpdater = CompatibleDataUpdater
