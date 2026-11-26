"""Keep-warm settings as number entities."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import MAX_KEEP_WARM_HOURS, MAX_KEEP_WARM_TEMP, MIN_KEEP_WARM_HOURS, MIN_KEEP_WARM_TEMP
from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([KeepWarmTemperature(c), KeepWarmTimeLimit(c)])


class _KettleNumber(KettleEntity, RestoreNumber):
    _attr_mode = NumberMode.BOX
    _restored: float | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            self._restored = last.native_value

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get(self._key, self._restored)


class KeepWarmTemperature(_KettleNumber):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_KEEP_WARM_TEMP
    _attr_native_max_value = MAX_KEEP_WARM_TEMP
    _attr_native_step = 1

    def __init__(self, c) -> None:
        super().__init__(c, "keep_warm_temperature")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_settings(keep_warm_temperature=int(value))


class KeepWarmTimeLimit(_KettleNumber):
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_native_min_value = MIN_KEEP_WARM_HOURS
    _attr_native_max_value = MAX_KEEP_WARM_HOURS
    _attr_native_step = 0.5

    def __init__(self, c) -> None:
        super().__init__(c, "keep_warm_time_limit")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_settings(keep_warm_time_limit=value)
