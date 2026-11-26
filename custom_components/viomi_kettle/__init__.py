"""Viomi / Xiaomi BLE kettle (V-SK152) with keep-warm settings."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback

from .const import (
    ACTIONS,
    CONF_PRODUCT_ID,
    CONF_TOKEN,
    DEFAULT_PRODUCT_ID,
    MAX_BACKOFF,
    MIN_RETRY,
    POLL_INTERVAL,
)
from .kettle import parse_advert, read_kettle

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


class KettleCoordinator:
    """Tracks adverts and polls settings over GATT while the kettle is active."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.address: str = entry.data[CONF_ADDRESS].upper()
        self.title: str = entry.title
        self.token = bytes.fromhex(entry.data[CONF_TOKEN])
        self.product_id: int = entry.data.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID)
        self.data: dict[str, Any] = {}
        self.active = False
        self._listeners: list[Callable[[], None]] = []
        self._polling = False
        self._last_poll = 0.0
        self._last_attempt = 0.0
        self._last_status: int | None = None
        self._failures = 0

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def async_advert(
        self, info: bluetooth.BluetoothServiceInfoBleak, change: bluetooth.BluetoothChange
    ) -> None:
        parsed = parse_advert(info.service_data)
        if parsed is None:
            return
        status, _temp = parsed
        self.active = True
        self.data["action"] = ACTIONS.get(status, f"unknown_{status}")
        changed = status != self._last_status
        self._last_status = status
        self._notify()
        # Settings only matter (and can only be read reliably) while the kettle
        # is heating or keeping warm; idle adverts don't trigger a connection.
        if status == 0:
            return
        now = time.monotonic()
        backoff = min(MIN_RETRY * (2 ** self._failures), MAX_BACKOFF)
        due = now - self._last_poll > POLL_INTERVAL or changed
        if due and not self._polling and now - self._last_attempt > backoff:
            self.hass.async_create_background_task(self._poll(), "viomi_kettle_poll")

    @callback
    def async_unavailable(self, info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self.active = False
        self._last_status = None
        self._notify()

    async def _poll(self) -> None:
        self._polling = True
        self._last_attempt = time.monotonic()
        try:
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug("Kettle %s not connectable right now", self.address)
                return
            result = await read_kettle(ble_device, self.address, self.token, self.product_id)
            _LOGGER.debug("Kettle %s read: %s", self.address, result)
            self.data.update(result)
            self._last_poll = time.monotonic()
            self._failures = 0
            self._notify()
        except Exception as err:  # noqa: BLE001 - BLE failures are routine at the edge of range
            self._failures += 1
            _LOGGER.info(
                "Kettle %s read failed (%d in a row): %r", self.address, self._failures, err
            )
        finally:
            self._polling = False


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = KettleCoordinator(hass, entry)
    entry.runtime_data = coordinator
    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            coordinator.async_advert,
            bluetooth.BluetoothCallbackMatcher(address=coordinator.address, connectable=False),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )
    entry.async_on_unload(
        bluetooth.async_track_unavailable(
            hass, coordinator.async_unavailable, coordinator.address, connectable=False
        )
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device_entry
) -> bool:
    """Allow removing stale devices (e.g. from earlier versions)."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
