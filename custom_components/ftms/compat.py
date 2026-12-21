"""Compatibility with FTMS machines that only support unacknowledged writes."""

from pyftms.client import client as ftms_client
from pyftms.client.const import CONTROL_POINT_UUID


class CompatibleBleakClient(ftms_client.BleakClient):
    """Select the supported write mode for the FTMS control point."""

    async def write_gatt_char(self, char_specifier, data, response=None):
        if char_specifier == CONTROL_POINT_UUID and response is True:
            characteristic = self.services.get_characteristic(CONTROL_POINT_UUID)
            if characteristic is not None:
                properties = characteristic.properties
                if "write" not in properties and "write-without-response" in properties:
                    response = False

        await super().write_gatt_char(char_specifier, data, response=response)


def install_compatibility_patch():
    """Use the compatible client only for connections created by pyftms."""
    ftms_client.BleakClient = CompatibleBleakClient
