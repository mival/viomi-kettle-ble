"""Viomi / Xiaomi BLE kettle (V-SK152) with keep-warm settings."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import (
    ACTIONS,
    CONF_PRODUCT_ID,
    CONF_TOKEN,
    COOLING_MARGIN,
    KEEP_WARM_TYPE_CODES,
    DEFAULT_PRODUCT_ID,
    MAX_BACKOFF,
    MIN_RETRY,
    POLL_INTERVAL,
    REHEAT_RISE,
)
from .kettle import parse_advert, read_kettle, write_kettle

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT]


class KettleCoordinator:
    """Tracks adverts and polls settings over GATT while the kettle is active."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.address: str = entry.data[CONF_ADDRESS].upper()
        self.title: str = entry.title
        # Parent device for via_device_id: the xiaomi_ble device with the same MAC.
        parent = next(
            (
                device
                for device in dr.async_get(hass).async_get_devices(
                    connections={(dr.CONNECTION_BLUETOOTH, self.address)}
                )
                if device.config_entry_id != entry.entry_id
            ),
            None,
        )
        self.via_device_id: str | None = parent.id if parent else None
        self.token = bytes.fromhex(entry.data[CONF_TOKEN])
        self.product_id: int = entry.data.get(CONF_PRODUCT_ID, DEFAULT_PRODUCT_ID)
        self.data: dict[str, Any] = {}
        self.active = False
        self._listeners: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()
        self._last_poll = 0.0
        self._last_attempt = 0.0
        self._last_status: int | None = None
        self._failures = 0
        # Connection health for the "Connection" entity: True while the kettle is
        # active and the latest GATT read/write succeeded.
        self.connected = False
        self.last_connected = None
        self.last_error: str | None = None
        # The kettle reports "keep warm" right after a boil in boil-and-cool mode,
        # while the water is still cooling down to the target. These track whether
        # the water has come down to the target since keep-warm started.
        self._kw_reached = False
        self._kw_min_temp: int | None = None
        self._last_temp: int | None = None

    @property
    def failures(self) -> int:
        return self._failures

    @callback
    def _connection_ok(self) -> None:
        self.connected = True
        self.last_connected = dt_util.utcnow()
        self.last_error = None
        self._failures = 0

    @callback
    def _connection_failed(self, error: str) -> None:
        self.connected = False
        self.last_error = error[:200]
        self._failures += 1

    def _derive_action(self, raw: str, temp: int | None) -> str:
        """Turn the kettle's raw activity into what the water is really doing."""
        if raw != "keep_warm":
            self._kw_reached = False
            self._kw_min_temp = None
            return raw
        target = self.data.get("keep_warm_temperature")
        if not self._kw_reached and temp and target is not None:
            # Reached when the water is at the target, or when it warms up again
            # (the heater kicked in, even if its threshold sits above the target).
            if temp <= target + COOLING_MARGIN or (
                self._kw_min_temp is not None and temp >= self._kw_min_temp + REHEAT_RISE
            ):
                self._kw_reached = True
            else:
                self._kw_min_temp = min(temp, self._kw_min_temp or temp)
        if self._kw_reached or target is None:
            return "keep_warm"
        return "cooling"

    @callback
    def _apply_read(self, result: dict[str, Any]) -> None:
        """Merge a GATT read into data, keeping the derived activity."""
        old_target = self.data.get("keep_warm_temperature")
        self.data.update(result)
        if self.data.get("keep_warm_temperature") != old_target:
            # A new target: the water has to come down (or up) to it again.
            self._kw_reached = False
            self._kw_min_temp = None
        raw = result.get("action") or (
            ACTIONS.get(self._last_status) if self._last_status is not None else None
        )
        if raw:
            self.data["action"] = self._derive_action(
                raw, result.get("current_temperature") or self._last_temp
            )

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
        status, temp = parsed
        self.active = True
        if temp:
            self._last_temp = temp
        self.data["action"] = self._derive_action(ACTIONS.get(status, f"unknown_{status}"), temp)
        changed = status != self._last_status
        self._last_status = status
        # Settings only matter (and can only be read reliably) while the kettle
        # is heating or keeping warm; idle adverts don't trigger a connection,
        # and an idle kettle doesn't accept one, so it counts as disconnected.
        if status == 0:
            self.connected = False
            self._notify()
            return
        self._notify()
        now = time.monotonic()
        backoff = min(MIN_RETRY * (2 ** self._failures), MAX_BACKOFF)
        due = now - self._last_poll > POLL_INTERVAL or changed
        if due and not self._lock.locked() and now - self._last_attempt > backoff:
            self.hass.async_create_background_task(self._poll(), "viomi_kettle_poll")

    @callback
    def async_unavailable(self, info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self.active = False
        self._last_status = None
        self.connected = False
        self._kw_reached = False
        self._kw_min_temp = None
        self._notify()

    def _ble_device(self):
        return bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )

    async def _poll(self) -> None:
        if self._lock.locked():
            return
        async with self._lock:
            self._last_attempt = time.monotonic()
            try:
                ble_device = self._ble_device()
                if ble_device is None:
                    _LOGGER.debug("Kettle %s not connectable right now", self.address)
                    if self.connected:
                        self.connected = False
                        self.last_error = "not connectable"
                        self._notify()
                    return
                result = await read_kettle(ble_device, self.address, self.token, self.product_id)
                _LOGGER.debug("Kettle %s read: %s", self.address, result)
                self._apply_read(result)
                self._last_poll = time.monotonic()
                self._connection_ok()
                self._notify()
            except Exception as err:  # noqa: BLE001 - BLE failures are routine at the edge of range
                self._connection_failed(repr(err))
                self._notify()
                _LOGGER.info(
                    "Kettle %s read failed (%d in a row): %r", self.address, self._failures, err
                )

    async def async_set_settings(
        self,
        *,
        keep_warm_type: str | None = None,
        keep_warm_temperature: int | None = None,
        keep_warm_time_limit: float | None = None,
    ) -> None:
        """Write keep-warm settings; unspecified values keep their current setting."""
        kw_type = keep_warm_type or self.data.get("keep_warm_type")
        kw_temp = keep_warm_temperature or self.data.get("keep_warm_temperature")
        if kw_type is None or kw_temp is None:
            raise HomeAssistantError(
                "Current kettle settings are unknown yet; wait until they have been read once"
            )
        async with self._lock:
            ble_device = self._ble_device()
            if ble_device is None:
                raise HomeAssistantError(
                    "The kettle is not reachable. It only accepts changes while it is "
                    "on its base and active (heating or keeping warm)."
                )
            try:
                result = await write_kettle(
                    ble_device,
                    self.address,
                    self.token,
                    self.product_id,
                    keep_warm_type=KEEP_WARM_TYPE_CODES[kw_type],
                    keep_warm_temperature=int(kw_temp),
                    keep_warm_time_limit=keep_warm_time_limit,
                )
            except Exception as err:
                self._connection_failed(repr(err))
                self._notify()
                raise HomeAssistantError(f"Writing to the kettle failed: {err!r}") from err
            _LOGGER.debug("Kettle %s written, read back: %s", self.address, result)
            self._apply_read(result)
            self._last_poll = time.monotonic()
            self._connection_ok()
            self._notify()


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
