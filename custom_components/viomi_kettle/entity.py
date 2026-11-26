"""Base entity for the Viomi kettle."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from . import KettleCoordinator


class KettleEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: KettleCoordinator, key: str) -> None:
        self.coordinator = coordinator
        self._key = key
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_translation_key = key
        # Same identifier as the core xiaomi_ble integration, so the entities
        # join the existing kettle device instead of creating a new one.
        self._attr_device_info = DeviceInfo(
            identifiers={(CONNECTION_BLUETOOTH, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.async_add_listener(self._handle_update))

    def _handle_update(self) -> None:
        self.async_write_ha_state()
