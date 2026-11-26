"""Binary sensors for the Viomi kettle."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([KettleKeepWarm(entry.runtime_data)])


class KettleKeepWarm(KettleEntity, BinarySensorEntity):
    """On while the kettle is keeping water warm."""

    def __init__(self, c) -> None:
        super().__init__(c, "keeping_warm")

    @property
    def is_on(self) -> bool:
        return self.coordinator.active and self.coordinator.data.get("action") == "keep_warm"
