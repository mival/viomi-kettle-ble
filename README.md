# Viomi Kettle (BLE) for Home Assistant

Custom integration for the Xiaomi / Viomi smart kettle **V-SK152** (`yunmi.kettle.v7`, Bluetooth only).
It adds what the built-in *Xiaomi BLE* integration can't see: the kettle's mode and its keep-warm settings.

| Entity | Source | Notes |
|---|---|---|
| Mode (`idle` / `heating` / `cooling` / `keep_warm`) | BLE advertisement | instant, unavailable when the kettle stops advertising |
| Keeping warm (binary) | BLE advertisement | |
| Keep-warm temperature (number, 40–95 °C) | GATT read/write | restored after restart |
| Keep-warm time limit (number, 0.5–12 h) | GATT read/write | restored after restart |
| Keep-warm type (select: `heat_up` / `boil_and_cool`) | GATT read/write | restored after restart |
| Keep-warm elapsed (min) | GATT read | only while keeping warm |

Entities live on their own device (named after the config entry), linked under the *Xiaomi BLE*
kettle device via `via_device`. Home Assistant only lets one integration own a device.

## How it works

- The kettle only advertises while it is active (heating / keep-warm, and ~10 minutes after).
- Mode comes straight from the MiBeacon `0x1005` object in the advertisement (status byte `0` idle, `1` heating, `3` keep-warm).
- When the mode changes, or every 5 minutes while heating / keeping warm, the integration connects briefly,
  logs in and reads the settings, then disconnects so the Mi Home app can still connect. Idle adverts never
  trigger a connection; failed connections back off exponentially (45 s → 10 min).

## Changing settings

The keep-warm temperature, time limit and type can be changed from Home Assistant. The kettle only
accepts connections while it is on its base and active (heating, keeping warm, or shortly after);
at other times the change fails with an error and nothing is written.

## Requirements

- A Bluetooth adapter or **ESPHome Bluetooth proxy with active connections** in range of the kettle.
  The connection needs a better signal than advertisements alone (around −85 dBm or stronger).
- The kettle's **BLE token** from the Xiaomi cloud (24 hex characters), e.g. from
  [Xiaomi Cloud Tokens Extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor).
  Use the token of the account the kettle is paired with; a random token is rejected by a paired kettle,
  while the real one keeps the Mi Home app working.

## Installation

HACS → ⋮ → *Custom repositories* → add this repository as *Integration*, install, restart Home Assistant.
Then *Settings → Devices & services → Add integration → Viomi Kettle (BLE)* and enter the MAC address,
the token and the product ID (`1116` for V-SK152).

## Credits

Login protocol from [drndos/mikettle](https://github.com/drndos/mikettle) and
[aprosvetova/xiaomi-kettle](https://github.com/aprosvetova/xiaomi-kettle) (YM-K1501 research).
Not affiliated with Xiaomi or Viomi.
