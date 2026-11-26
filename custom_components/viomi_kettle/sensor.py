"""Sensors for the Viomi kettle."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ACTIONS
from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities(
        [
            KettleActionSensor(c),
            KettleElapsedSensor(c),
        ]
    )


class KettleActionSensor(KettleEntity, SensorEntity):
    """Current activity from adverts: idle / heating / cooling / keep_warm."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(ACTIONS.values())

    def __init__(self, c) -> None:
        super().__init__(c, "action")

    @property
    def available(self) -> bool:
        return self.coordinator.active

    @property
    def native_value(self):
        value = self.coordinator.data.get("action")
        return value if value in self._attr_options else None


class KettleElapsedSensor(KettleEntity, SensorEntity):
    """Minutes spent in keep-warm (only while keeping warm)."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, c) -> None:
        super().__init__(c, "keep_warm_elapsed")

    @property
    def available(self) -> bool:
        return self.coordinator.active and self.coordinator.data.get("action") == "keep_warm"

    @property
    def native_value(self):
        return self.coordinator.data.get("keep_warm_elapsed")
