"""Sensors for the Viomi kettle."""

from __future__ import annotations

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ACTIONS, KEEP_WARM_TYPES
from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities(
        [
            KettleActionSensor(c),
            KettleSettingSensor(c, "keep_warm_temperature", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS),
            KettleSettingSensor(c, "keep_warm_time_limit", SensorDeviceClass.DURATION, UnitOfTime.HOURS),
            KettleSettingSensor(c, "keep_warm_type", SensorDeviceClass.ENUM, None, list(KEEP_WARM_TYPES.values())),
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


class KettleSettingSensor(KettleEntity, RestoreSensor):
    """A kettle setting read over GATT; restored across restarts."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, c, key, device_class, unit, options=None) -> None:
        super().__init__(c, key)
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        if options:
            self._attr_options = options
        if device_class == SensorDeviceClass.TEMPERATURE:
            self._attr_suggested_display_precision = 0
        self._restored = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None:
            self._restored = last.native_value

    @property
    def native_value(self):
        return self.coordinator.data.get(self._key, self._restored)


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
