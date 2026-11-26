"""Keep-warm type as a select entity."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import KEEP_WARM_TYPES
from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([KeepWarmType(entry.runtime_data)])


class KeepWarmType(KettleEntity, SelectEntity, RestoreEntity):
    _attr_options = list(KEEP_WARM_TYPES.values())
    _restored: str | None = None

    def __init__(self, c) -> None:
        super().__init__(c, "keep_warm_type")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None and last.state in self._attr_options:
            self._restored = last.state

    @property
    def current_option(self) -> str | None:
        return self.coordinator.data.get("keep_warm_type", self._restored)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_settings(keep_warm_type=option)
