"""BLE protocol for Xiaomi/Viomi kettles (MiKettle legacy auth)."""

from __future__ import annotations

import asyncio
from typing import Any

from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import ACTIONS, KEEP_WARM_TYPES, MODES

UUID_AUTH_INIT = "00000010-0000-1000-8000-00805f9b34fb"
UUID_AUTH = "00000001-0000-1000-8000-00805f9b34fb"
UUID_VERSION = "00000004-0000-1000-8000-00805f9b34fb"
UUID_SETUP = "0000aa01-0000-1000-8000-00805f9b34fb"
UUID_STATUS = "0000aa02-0000-1000-8000-00805f9b34fb"
UUID_TIME = "0000aa04-0000-1000-8000-00805f9b34fb"
UUID_BOIL = "0000aa05-0000-1000-8000-00805f9b34fb"

KEY1 = bytes.fromhex("90CA85DE")
KEY2 = bytes.fromhex("92AB54FA")

FE95 = "0000fe95-0000-1000-8000-00805f9b34fb"


class KettleAuthError(Exception):
    """Kettle rejected the login."""


def _rc4(key: bytes, data: bytes) -> bytes:
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 0xFF
        s[i], s[j] = s[j], s[i]
    i = j = 0
    out = bytearray()
    for b in data:
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        out.append(b ^ s[(s[i] + s[j]) & 0xFF])
    return bytes(out)


def _mix(mac: str, pid: int) -> tuple[bytes, bytes]:
    m = bytes.fromhex(mac.replace(":", ""))[::-1]
    mix_a = bytes([m[0], m[2], m[5], pid & 0xFF, pid & 0xFF, m[4], m[5], m[1]])
    mix_b = bytes([m[0], m[2], m[5], (pid >> 8) & 0xFF, m[4], m[0], m[5], pid & 0xFF])
    return mix_a, mix_b


def parse_advert(service_data: dict[str, bytes]) -> tuple[int, int] | None:
    """Return (status, temperature) from a MiBeacon 0x1005 object, if present."""
    data = service_data.get(FE95)
    if not data:
        return None
    idx = bytes(data).find(b"\x05\x10\x02")
    if idx < 0 or idx + 5 > len(data):
        return None
    return data[idx + 3], data[idx + 4]


def parse_status(d: bytes) -> dict[str, Any]:
    """Parse the aa02 status notification."""
    out: dict[str, Any] = {
        "action": ACTIONS.get(d[0]),
        "mode": MODES.get(d[1]),
        "keep_warm_temperature": d[4],
        "current_temperature": d[5],
        "keep_warm_type": KEEP_WARM_TYPES.get(d[6]),
    }
    if len(d) >= 9:
        out["keep_warm_elapsed"] = int.from_bytes(d[7:9], "little")
    return out


async def _session(
    ble_device: BLEDevice,
    mac: str,
    token: bytes,
    product_id: int,
    writes: list[tuple[str, bytes]] | None = None,
) -> dict[str, Any]:
    """Connect, authenticate, apply optional writes, then read settings + status."""
    mix_a, mix_b = _mix(mac, product_id)
    client = await establish_connection(
        BleakClientWithServiceCache, ble_device, ble_device.name or mac, max_attempts=3
    )
    try:
        auth_q: asyncio.Queue[bytes] = asyncio.Queue()
        await client.start_notify(UUID_AUTH, lambda _, d: auth_q.put_nowait(bytes(d)))
        await client.write_gatt_char(UUID_AUTH_INIT, KEY1, response=True)
        await client.write_gatt_char(UUID_AUTH, _rc4(mix_a, token), response=True)
        reply = await asyncio.wait_for(auth_q.get(), 10)
        if _rc4(mix_b, _rc4(mix_a, reply)) != token:
            raise KettleAuthError("token verification failed")
        await client.write_gatt_char(UUID_AUTH, _rc4(token, KEY2), response=True)
        await client.read_gatt_char(UUID_VERSION)

        for uuid, value in writes or []:
            await client.write_gatt_char(uuid, value, response=True)

        setup = bytes(await client.read_gatt_char(UUID_SETUP))
        time_limit = bytes(await client.read_gatt_char(UUID_TIME))
        boil = bytes(await client.read_gatt_char(UUID_BOIL))

        status_q: asyncio.Queue[bytes] = asyncio.Queue()
        await client.start_notify(UUID_STATUS, lambda _, d: status_q.put_nowait(bytes(d)))
        try:
            status = await asyncio.wait_for(status_q.get(), 5)
        except TimeoutError:
            status = None
    finally:
        await client.disconnect()

    data: dict[str, Any] = {
        "keep_warm_type": KEEP_WARM_TYPES.get(setup[0]),
        "keep_warm_temperature": setup[1],
        "keep_warm_time_limit": time_limit[0] / 2,
        "boil_mode": boil[0],
    }
    if status:
        data.update(parse_status(status))
    return data


async def read_kettle(
    ble_device: BLEDevice, mac: str, token: bytes, product_id: int
) -> dict[str, Any]:
    """Read settings and one status frame."""
    return await _session(ble_device, mac, token, product_id)


async def write_kettle(
    ble_device: BLEDevice,
    mac: str,
    token: bytes,
    product_id: int,
    *,
    keep_warm_type: int,
    keep_warm_temperature: int,
    keep_warm_time_limit: float | None = None,
) -> dict[str, Any]:
    """Write keep-warm settings, then read everything back."""
    writes = [(UUID_SETUP, bytes([keep_warm_type, keep_warm_temperature]))]
    if keep_warm_time_limit is not None:
        writes.append((UUID_TIME, bytes([round(keep_warm_time_limit * 2)])))
    return await _session(ble_device, mac, token, product_id, writes)
