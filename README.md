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
| ES Energy Save AWC6/19-R32-M indoor controller + 15 kW monobloc | 218 | ✅ Works (0.1.0) | [@Barracuda1984](https://github.com/Barracuda1984) |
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
| Active faults | – | Diagnostic. Number of active E faults (unverified, see [Faults](#faults)); S faults are not counted |
| Fault bits | – | Diagnostic. The raw fault words, e.g. `0x00000000 0x00040000`; attributes list the set bits, the panel codes (a `?` marks a guess) and their name and severity |
| Fault severity | – | Worst active fault: No fault, Unit keeps working, Reduced operation, Compressor stops, Unit stops, Unidentified fault. **Partly a guess**, see [Faults](#faults) |
| Panel software | – | Diagnostic |

### Binary sensors

| Entity | On when |
|--------|---------|
| Pump P0 / P1 / P2 | The circulation pump runs |
| Electric heater | The electric heater runs (its run time counts up) |
| Fault | The panel reports a fault (any fault bit set or a non-zero fault count). Use this one in automations. |
| Outdoor unit communication | Diagnostic. Off while the panel shows S05: the indoor controller has lost the link to the outdoor unit. The outdoor values (pressures, outdoor and refrigerant temperatures, supply voltage) then keep their last value, they are not current. |
| Defrost | The outdoor unit defrosts: compressor running, outdoor fan stopped, expansion valve shut. The panel has no defrost flag that we know of; this pattern matched every defrost seen so far and nothing else. |

The settings frame is received but not turned into entities yet; its values are in the diagnostics.

### Faults

The live frame carries two fault words (bit fields) and a fault count. What is known (panel software 218):

| Panel | Fault word | Bit | Fault count | Status |
|-------|-----------|-----|-------------|--------|
| S05 alone (no link to the outdoor unit) | 1 | 18 | 0 | ✅ **Verified** by switching the outdoor unit off |
| S07 alone (water outlet above 57 °C) | 1 | 20 | 0 | ✅ **Verified** in normal operation; the S guess below had predicted it |
| E05 + E06 together | 0 | 17 and 18 | 2 | ⚠️ Seen, but which bit is E05 and which E06 is a **guess** |
| Any other bit | 0 or 1 | | | ⚠️ **Guess**: word 0 = E codes at bit = code + 12, word 1 = S codes at bit = code + 13 (fits S05 and S07) |

> [!IMPORTANT]
> Except for S05 and S07, the codes are **guesses** derived from three incidents. A guessed code ends with `?` (e.g. `S02?`) and has `verified: false` in the **Fault bits** attributes. **Fault severity** follows the guessed code, so it is a guess too. The **Fault** on/off state does not depend on any guess.

Names and severities come from Appendix A of the [ES installation manual R32 V8 v3.1](https://energysave.se/media/2025/07/installation-manual-es-energy-save-air-to-water-heat-pump-r32-v8-series_3-1.pdf) ("Heat pump status" column). The codes seen so far carry exactly the texts of that table, so it fits the older units too. Severity levels:

| Severity | Manual says | Examples |
|----------|-------------|----------|
| Unit stops | "Unit stops", or the unit stays off until it is repowered | E10–E19, S03 flow switch, S04/S05 communication, S08 defrosting failure, S10, S11 |
| Compressor stops | "Compressor stops"; usually recovers on its own | E01–E08, S02 low flow, S06/S07 water outlet temperature |
| Reduced operation | "Quit current defrosting" | S09 |
| Unit keeps working | Failure shown, unit runs on | S12 |
| Unidentified fault | A fault the table cannot name (unknown bit, or only the fault count is set) | |

- **Fault** (on/off) is the entity to automate on: it covers both words and the count.
- **Fault severity** helps to tell a stopped unit from a short protection, within the limits above.
- **Active faults** seems to count E faults only.
- **Fault bits** lists the set bits (e.g. `w1:18`), the codes (`S07`, `S02?`, or `w1:5 (unknown)` outside the table) and for each its name, severity and whether it is verified.

S07 (compressor stops when the water outlet is above 57 °C in heating or hot water) shows up every few days on the tested unit, mostly during hot water, and clears by itself within a minute or two (the electric heater may finish the hot water). If you automate on **Fault**, add a delay (e.g. `for: "00:10:00"`) or use **Fault severity** so short protections like this one do not alert you.

**When your panel shows a fault**, please download the diagnostics while it is active and open an issue with the code(s) from the panel. Every new code confirms or corrects the guess.

## Diagnostics

Device page → ⋮ → **Download diagnostics**. The file holds the connection state, frame counters, the raw live and settings values by position and the fault words in hex. The module's address and MAC address are removed. Please attach it to bug and compatibility reports.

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
