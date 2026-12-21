"""Bluetooth compatibility for write-only control points and UREVO E1L."""

import asyncio
import logging

from bleak.uuids import normalize_uuid_str
from pyftms import TrainingStatusCode
from pyftms.client import client as ftms_client
from pyftms.client.backends.event import ControlEvent, UpdateEvent
from pyftms.client.const import CONTROL_POINT_UUID, TREADMILL_DATA_UUID
from pyftms.models import ControlCode, ControlModel, ResultCode, StopPauseCode


_LOGGER = logging.getLogger(__name__)


class CompatibleBleakClient(ftms_client.BleakClient):
    """Discover the UREVO service and select the supported control write mode."""

    def __init__(self, *args, services=None, **kwargs):
        if services is not None:
            services = [*services, normalize_uuid_str("fff0")]
        super().__init__(*args, services=services, **kwargs)
        self.urevo_write_characteristic = None
        self.urevo_status = None
        self._urevo_reply = None
        self._urevo_expected_opcode = None
        self._urevo_command_lock = asyncio.Lock()

    def handle_urevo_reply(self, data):
        if (
            len(data) >= 5
            and data[:2] == b"\x02\x53"
            and data[-1] == 3
            and ((sum(data[1:-2]) & 0xFF) ^ 0x5A) == data[-2]
            and data[2] == self._urevo_expected_opcode
            and self._urevo_reply is not None
            and not self._urevo_reply.done()
        ):
            self._urevo_reply.set_result(bytes(data))

    async def urevo_command(self, frame, timeout):
        """Send one recorded command and wait for its vendor acknowledgement."""
        async with self._urevo_command_lock:
            self._urevo_expected_opcode = frame[2]
            self._urevo_reply = asyncio.get_running_loop().create_future()
            try:
                write = self.urevo_write_characteristic
                await self.write_gatt_char(
                    write, frame, response="write" in write.properties
                )
                return await asyncio.wait_for(self._urevo_reply, timeout=timeout)
            finally:
                self._urevo_expected_opcode = None
                self._urevo_reply = None

    async def write_gatt_char(self, char_specifier, data, response=None):
        if char_specifier == CONTROL_POINT_UUID and response is True:
            characteristic = self.services.get_characteristic(CONTROL_POINT_UUID)
            if characteristic is not None:
                properties = characteristic.properties
                if "write" not in properties and "write-without-response" in properties:
                    response = False

        await super().write_gatt_char(char_specifier, data, response=response)


class CompatibleMachineController(ftms_client.MachineController):
    """Use the recorded vendor commands for the UREVO E1L motor controls."""

    async def write_command(self, cli, code=None, *, timeout=2.0, **kwargs):
        if getattr(cli, "urevo_write_characteristic", None) is None:
            return await super().write_command(cli, code, timeout=timeout, **kwargs)

        request = ControlModel(code=code, **kwargs)
        if request.code == ControlCode.START_RESUME:
            if cli.urevo_status in (0x02, 0x03):
                return ResultCode.SUCCESS
            # The UREVO app capture includes the full start frame and a
            # separate resume acknowledgement when the belt is paused.
            if cli.urevo_status == 0x0A:
                frame = bytes.fromhex("0253090603")
            elif cli.urevo_status in (0x00, 0x01, 0x06):
                frame = bytes.fromhex("02530100000000000000000e03")
            else:
                return ResultCode.NOT_PERMITTED
            event_id = "start"
        elif request.code == ControlCode.STOP_PAUSE:
            if request.stop_pause == StopPauseCode.STOP:
                frame = bytes.fromhex("0253030c03")
                event_id = "stop"
            else:
                frame = bytes.fromhex("02530a0703")
                event_id = "pause"
        elif request.code == ControlCode.SPEED:
            # The native target speed is a whole number of tenths of mph.
            speed = round(request.target_speed / 0.1609344)
            if not 6 <= speed <= 40:
                return ResultCode.INVALID_PARAMETER
            payload = bytes((0x53, 0x02, speed, 0x00))
            frame = b"\x02" + payload + bytes(((sum(payload) & 0xFF) ^ 0x5A, 0x03))
            event_id = None
        else:
            return await super().write_command(cli, code, timeout=timeout, **kwargs)

        try:
            reply = await cli.urevo_command(frame, timeout)
        except TimeoutError:
            _LOGGER.warning("UREVO command %02x was not acknowledged", frame[2])
            return ResultCode.FAILED

        if frame[2] == 0x01:
            acknowledged = len(reply) == 6 and reply[3] > 0
        else:
            acknowledged = reply == frame
        if not acknowledged:
            _LOGGER.warning("UREVO command %02x was rejected (reply %s)", frame[2], reply.hex())
            return ResultCode.FAILED

        if event_id is not None:
            self._cb(ControlEvent(event_id=event_id, event_source="callback"))
        return ResultCode.SUCCESS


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

        cli.urevo_write_characteristic = write
        self._urevo_cli = cli
        await cli.start_notify(notify, self._on_urevo_status)
        # URTM041 status-stream request from the device captures at
        # https://github.com/blak3r/treadspan/tree/main/protocol-analysis/urevo-E1L.
        await cli.write_gatt_char(
            write, bytes.fromhex("02510b03"), response="write" in write.properties
        )
        # The same app capture queries device information before motor control.
        await cli.write_gatt_char(
            write, bytes.fromhex("0250030903"), response="write" in write.properties
        )
        _LOGGER.debug("Requested UREVO status stream")

    def _on_urevo_status(self, characteristic, data):
        if data[:2] == b"\x02\x53":
            self._urevo_cli.handle_urevo_reply(data)
            return

        # URTM041 frame layout and checksum, documented at
        # https://github.com/marcuspuchalla/trot/blob/main/crates/trot-core/src/drivers/urevo.rs.
        # Wire units are tenths of mph and hundredths of a mile.
        if len(data) < 6 or data[:2] != b"\x02\x51" or data[-1] != 3:
            return
        if ((sum(data[:-2]) & 0xFF) ^ 0x5A) != data[-2]:
            return

        status = data[2]
        self._urevo_cli.urevo_status = status
        training_status = {
            0x00: TrainingStatusCode.IDLE,
            0x01: TrainingStatusCode.POST_WORKOUT,
            0x02: TrainingStatusCode.PRE_WORKOUT,
            0x03: TrainingStatusCode.MANUAL_MODE,
            0x04: TrainingStatusCode.COOL_DOWN,
            0x06: TrainingStatusCode.IDLE,
            0x0A: TrainingStatusCode.IDLE,
        }.get(status, TrainingStatusCode.OTHER)
        belt_state = {
            0x00: "standby",
            0x01: "stopped",
            0x02: "starting",
            0x03: "running",
            0x04: "pausing",
            0x06: "sleeping",
            0x0A: "paused",
        }.get(status, "unknown")
        update = {"training_status": training_status, "belt_state": belt_state}

        if len(data) >= 15:
            update.update({
                "speed_instant": round(
                    int.from_bytes(data[3:5], "little") * 0.1609344, 2
                ),
                "time_elapsed": int.from_bytes(data[5:7], "little"),
                "distance_total": round(int.from_bytes(data[7:9], "little") * 16.09344),
                # The related UREVO URTM059 protocol documents this field
                # in tenths of a kilocalorie (Underfoot PROTOCOL.md).
                "energy_total": int.from_bytes(data[9:11], "little") / 10,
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
    ftms_client.MachineController = CompatibleMachineController
