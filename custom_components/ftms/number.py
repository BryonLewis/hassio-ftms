"""FTMS integration button platform."""

import dataclasses as dc
import logging

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
)
from homeassistant.const import UnitOfPower, UnitOfSpeed
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.unit_conversion import SpeedConverter
from homeassistant.exceptions import HomeAssistantError
from pyftms.models import ResultCode
from pyftms.client import const as c

from . import FtmsConfigEntry
from .entity import FtmsEntity

_LOGGER = logging.getLogger(__name__)

_NUMBERS_SENSORS_MAP = {
    c.TARGET_SPEED: c.SPEED_INSTANT,
    c.TARGET_INCLINATION: c.INCLINATION,
    c.TARGET_RESISTANCE: c.RESISTANCE_LEVEL,
    c.TARGET_POWER: c.POWER_INSTANT,
}

_SPEED = NumberEntityDescription(
    key=c.TARGET_SPEED,
    device_class=NumberDeviceClass.SPEED,
    native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
)

_INCLINATION = NumberEntityDescription(
    key=c.TARGET_INCLINATION,
    native_unit_of_measurement="%",
)

_RESISTANCE_LEVEL = NumberEntityDescription(
    key=c.TARGET_RESISTANCE,
)

_POWER = NumberEntityDescription(
    key=c.TARGET_POWER,
    device_class=NumberDeviceClass.POWER,
    native_unit_of_measurement=UnitOfPower.WATT,
)

_ENTITIES = (
    _RESISTANCE_LEVEL,
    _POWER,
    _SPEED,
    _INCLINATION,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FtmsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a FTMS number entry."""

    entities, ranges_ = [], entry.runtime_data.ftms.supported_ranges

    for desc in _ENTITIES:
        if range_ := ranges_.get(desc.key):
            if (
                desc.key == c.TARGET_SPEED
                and entry.runtime_data.ftms.device_info.get("model") == "URTM041"
            ):
                entities.append(
                    FtmsNumberEntity(
                        entry=entry,
                        description=dc.replace(
                            desc,
                            native_unit_of_measurement=UnitOfSpeed.MILES_PER_HOUR,
                            native_min_value=0.6,
                            native_max_value=4.0,
                            native_step=0.1,
                        ),
                    )
                )
                continue
            entities.append(
                FtmsNumberEntity(
                    entry=entry,
                    description=dc.replace(
                        desc,
                        native_min_value=range_.min_value,
                        native_max_value=range_.max_value,
                        native_step=range_.step,
                    ),
                )
            )

    async_add_entities(entities)


class FtmsNumberEntity(FtmsEntity, NumberEntity):
    """Representation of FTMS numbers."""

    def __init__(self, entry, description) -> None:
        super().__init__(entry, description)
        if self.native_unit_of_measurement == UnitOfSpeed.MILES_PER_HOUR:
            self._attr_native_value = self.native_min_value

    async def async_set_native_value(self, value: float) -> None:
        """Update the current value from HA."""

        requested_value = value
        if self.native_unit_of_measurement == UnitOfSpeed.MILES_PER_HOUR:
            value = SpeedConverter.convert(
                value, UnitOfSpeed.MILES_PER_HOUR, UnitOfSpeed.KILOMETERS_PER_HOUR
            )
        result = await self.ftms.set_setting(self.key, value)
        if result != ResultCode.SUCCESS:
            raise HomeAssistantError(f"Treadmill setting failed: {result.name}")
        if self.native_unit_of_measurement == UnitOfSpeed.MILES_PER_HOUR:
            self._attr_native_value = requested_value
            self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""

        e, key = self.coordinator.data, self.key

        if e.event_id == "update":
            if (key := _NUMBERS_SENSORS_MAP.get(key)) is None:
                return

        elif e.event_id != "setup":
            return

        if (value := e.event_data.get(key)) is not None:
            if self.native_unit_of_measurement == UnitOfSpeed.MILES_PER_HOUR:
                value = round(
                    SpeedConverter.convert(
                        value, UnitOfSpeed.KILOMETERS_PER_HOUR, UnitOfSpeed.MILES_PER_HOUR
                    ),
                    1,
                )
                if not self.native_min_value <= value <= self.native_max_value:
                    return
            self._attr_native_value = value
            self.async_write_ha_state()
