"""Binary sensors for the Viomi kettle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import KettleEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([KettleKeepWarm(c), KettleConnected(c)])


class KettleKeepWarm(KettleEntity, BinarySensorEntity):
    """On while the kettle is keeping water warm."""

    def __init__(self, c) -> None:
        super().__init__(c, "keeping_warm")

    @property
    def is_on(self) -> bool:
        return self.coordinator.active and self.coordinator.data.get("action") == "keep_warm"


class KettleConnected(KettleEntity, BinarySensorEntity):
    """On while the kettle is active and the latest GATT read/write succeeded.

    The kettle only accepts connections while heating or keeping warm, so this
    is off whenever it is idle or off its base.
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, c) -> None:
        super().__init__(c, "connected")

    @property
    def is_on(self) -> bool:
        return self.coordinator.active and self.coordinator.connected

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "last_connected": c.last_connected.isoformat() if c.last_connected else None,
            "failures_in_row": c.failures,
            "last_error": c.last_error,
        }
