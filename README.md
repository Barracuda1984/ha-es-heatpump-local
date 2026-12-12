# Amitime Heat Pump (local) — Home Assistant Custom Integration

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![GitHub Release](https://img.shields.io/github/v/release/Barracuda1984/ha-es-heatpump-local)](https://github.com/Barracuda1984/ha-es-heatpump-local/releases)
[![Validate](https://github.com/Barracuda1984/ha-es-heatpump-local/actions/workflows/validate.yml/badge.svg)](https://github.com/Barracuda1984/ha-es-heatpump-local/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.9%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License](https://img.shields.io/github/license/Barracuda1984/ha-es-heatpump-local)](LICENSE)

Read your **ES Energy Save** air/water heat pump (made by **Amitime**, also sold as Heiko Thermal, Neoheat, …) in Home Assistant, **locally**, through the **USR-W600** Wi-Fi module that is already in the indoor unit.

- 🔇 **Listens only.** Home Assistant connects to the module's Socket A and never sends anything to the heat pump.
- ☁️ **The myheatpump.com cloud and app keep working**, unchanged. No module settings to change.
- 🔌 **Works when the cloud is down.** The heat pump keeps sending its data every 10 seconds when it cannot reach the cloud (tested for 45 minutes with the cloud blocked).
- 🌡️ Water temperatures, outdoor and room temperature, working mode, compressor, refrigerant circuit, fans, supply voltage, heater run times
- 🟢 Circulation pumps P0–P2, electric heater and defrost as binary sensors
- 🧙 UI setup; the heat pump is identified by the Wi-Fi module's MAC address
- 🌍 English and Czech
- 🩺 Downloadable diagnostics with the raw values, for bug and compatibility reports

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Barracuda1984&repository=ha-es-heatpump-local&category=integration)

> [!NOTE]
> Early version (0.x), developed and tested on one heat pump. Please compare the values with the panel or the portal and [report](https://github.com/Barracuda1984/ha-es-heatpump-local/issues/new?template=heat_pump_report.yml) what matches and what does not.

> [!IMPORTANT]
> Read-only. There is no climate entity and no way to change settings from Home Assistant. If you need that, see [Related projects and credits](#related-projects-and-credits).

## Compatibility

| Heat pump | Panel software | Status | Reported by |
|-----------|----------------|--------|-------------|
| ES Energy Save AWC6/19-R32-M indoor controller + 15 kW monobloc | 218 | 🚧 In testing | [@Barracuda1984](https://github.com/Barracuda1984) |
| Other ES AWC…-R32-M (V8) monoblocs | ? | ❓ Expected to work (same controller) | — |
| Heiko Thermal, Neoheat and other Amitime units with a USR-W600 | ? | ❓ Untested: same frames reported by other projects | — |
| ES Nordic split units | V2.05 / V2.38 | ❓ Untested: the frames have the same layout, the values may sit elsewhere | — |

**Have one of these?** Please file a [heat pump report](https://github.com/Barracuda1984/ha-es-heatpump-local/issues/new?template=heat_pump_report.yml) with the diagnostics file.

## How it works

```
heat pump panel ──RS-232── USR-W600 ──Socket B (TCP client)──▶ www.myheatpump.com:18899   (cloud, unchanged)
                                 └────Socket A (TCP server :8899)◀── Home Assistant (listens)
```

The panel pushes its values on its own: a **live frame** (45 values) every 10 seconds and a **settings frame** (138 values) every minute. The module copies everything the panel sends to both sockets. Home Assistant reads the copy on Socket A.

## Requirements

- A heat pump whose indoor unit has the **USR-W600** Wi-Fi module connected to your network (the one the myheatpump.com app uses).
- Home Assistant 2025.9 or newer that can reach the module on TCP port 8899.

## Wi-Fi module settings

Nothing needs to change on a factory-set module. To check:

1. Find the module's IP address in your router (often shown as `USR-W600` or with a USR IOT MAC address) and **give it a fixed address** (DHCP reservation).
2. Open `http://<module-ip>`. The factory login is `admin` / `admin`. **Change it** (System Setting): anyone on your network could otherwise reconfigure the module.
3. **Trans Setting** should show:
   - Serial port: 115200, 8, None, 1, NFC
   - Mode: **Transparent**
   - **Socket A**: Protocol **TCP-Server**, Port **8899**
   - Socket B: TCP-Client, port 18899, `www.myheatpump.com` (the cloud: leave it alone)

> [!WARNING]
> Socket A accepts any client on your network without a password, and whatever a client sends goes to the heat pump's panel. This integration never sends anything, but keep the module on a trusted network.

## Installation

### HACS (recommended)

Click the button above, or in HACS go to ⋮ → **Custom repositories**, add `https://github.com/Barracuda1984/ha-es-heatpump-local` with category **Integration**, then install **Amitime Heat Pump (local)** and restart Home Assistant.

### Manual

Copy `custom_components/amitime_local` into your `config/custom_components/` folder and restart Home Assistant.

## Configuration

[![Open your Home Assistant instance and start setting up the integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=amitime_local)

**Settings → Devices & services → Add integration → Amitime Heat Pump (local)**, then enter the module's address and port (8899). The setup waits for the first data from the heat pump, which takes up to 10 seconds (at most 30).

If the module gets a new address, use **⋮ → Reconfigure** on the integration. Entity IDs stay the same.

## Entities

Entities update whenever the heat pump sends data (every 10 seconds). They become unavailable when no data has arrived for 60 seconds, and come back with the next frame.

### Sensors

| Entity | Unit | Notes |
|--------|------|-------|
| Working mode | – | Standby, Hot water, Heating (cooling not seen yet) |
| Water outlet / inlet temperature | °C | Tuo / Tui in the portal |
| Hot water temperature | °C | TW, hot water tank |
| Heating water temperature | °C | TC |
| Mixing valve 1 / 2 temperature | °C | TV1 / TV2 |
| Room temperature | °C | TR |
| Target temperature | °C | The active setpoint (hot water or heating) |
| Outdoor temperature | °C | Ta |
| Compressor frequency | Hz | |
| Compressor current | A | |
| Compressor level | – | 0–10, "Calculated Comp. Speed" in the portal |
| Supply voltage | V | |
| Fan 1 / 2 speed | rpm | |
| Expansion valve opening | – | Steps |
| Discharge / suction pressure | bar | Pd / Ps |
| Discharge / suction temperature | °C | Td / Ts |
| Outdoor coil temperature | °C | Tp |
| Refrigerant liquid temperature | °C | Tup, **disabled by default** |
| Electric heater run time | h | "AH Working Time" |
| Hot water tank heater run time | h | "HWTBH Working Time" |
| Heating backup heater run time | h | "HBH Working Time" |
| Active faults | – | Diagnostic. Number of active faults (unverified, see [Faults](#faults)) |
| Fault bits | – | Diagnostic. Raw fault bit field, e.g. `0x00060000`; attributes list the set bits and a guess of the panel codes |
| Panel software | – | Diagnostic |

### Binary sensors

| Entity | On when |
|--------|---------|
| Pump P0 / P1 / P2 | The circulation pump runs |
| Electric heater | The electric heater runs (its run time counts up) |
| Fault | The panel reports a fault (any fault bit set or a non-zero fault count). Use this one in automations. |
| Defrost | The outdoor unit defrosts: compressor running, outdoor fan stopped, expansion valve shut. The panel has no defrost flag that we know of; this pattern matched every defrost seen so far and nothing else. |

The settings frame is received but not turned into entities yet; its values are in the diagnostics.

### Faults

Seen once so far (panel software 218): the panel showed **E05** and **E06** and the live frame carried the fault bits `0x00060000` (bits 17 and 18) and a fault count of 2. Both are 0 in normal operation. So:

- **Fault** (on/off) is reliable for that incident and is the entity to automate on.
- **Active faults** is probably the number of faults shown on the panel.
- **Codes (guess)** on **Fault bits** assumes bit *n* = code E(*n* − 12). One incident cannot prove which bit belongs to which code.

**When your panel shows a fault**, please download the diagnostics while it is active and open an issue with the code(s) from the panel. That is how the bit ↔ code table grows.

## Diagnostics

Device page → ⋮ → **Download diagnostics**. The file holds the connection state, frame counters, the raw live and settings values by position and the fault bits in hex. The module's address and MAC address are removed. Please attach it to bug and compatibility reports.

## Known limitations

- Read-only: no climate entity, no setpoints, no mode changes.
- Value positions are verified on one heat pump (panel software 218). Other software may send more values or put some elsewhere.
- One heat pump per Wi-Fi module. Data from another module on the same address is ignored.
- Cooling mode has not been observed yet.

## Related projects and credits

This integration was written from scratch. The protocol was worked out from the developer's own captures of Socket A, compared with the myheatpump.com portal. **No code from the projects below is included.**

- The [openHAB community thread](https://community.openhab.org/t/heat-pump-neoheat-any-clue-how-to-integrate-with-openhab/124752) on reading these heat pumps through the USR-W600, where this project started (the developer took part in it). It also has the first partial value map, which matched positions 0–12.
- [SectorTll/es-heatpump-local](https://github.com/SectorTll/es-heatpump-local) (MIT): local integration that redirects the module's Socket B to Home Assistant (the cloud stops) and answers the panel itself. Its [protocol notes](https://github.com/SectorTll/es-heatpump-local/blob/main/docs/PROTOCOL.md) gave the frame types, the value counts of other panel software (V2.05, V2.38) and the longest known frame, used for the decoder's limits.
- [ChrisMechanic/heiko-thermal-ha](https://github.com/ChrisMechanic/heiko-thermal-ha): local integration for Heiko Thermal through Socket A (Polish).
- [WombatFirst220/ha-es-heatpump](https://github.com/WombatFirst220/ha-es-heatpump): **cloud** integration through myheatpump.com, with **writable settings**, energy and a dashboard. It runs fine next to this one: this one reads locally, that one changes settings through the cloud.

## Development

```bash
scripts/setup                                  # .venv (tests) and .venv-dev (Home Assistant)
.venv/bin/pytest --cov                         # tests
scripts/simulator.py capture.bin [--speed 10]  # fake Socket A on 127.0.0.1:8899, replays captured bytes
scripts/develop                                # Home Assistant on http://localhost:8124
```

A capture is simply the bytes read from Socket A, e.g. `nc <module-ip> 8899 > capture.bin`. Captures contain the module's MAC address: do not publish them.

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Disclaimer

Unofficial community project, not affiliated with Amitime, ES Energy Save, USR IOT or myheatpump.com. Product names are used only to describe compatibility.
