# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Home Assistant custom integration (planned) for **Amitime-made air/water heat pumps** sold as ES Energy Save (AWC…-R32-M), Heiko Thermal and Neoheat. Domain: `amitime_local`. Target: HACS, minimum HA 2025.9.0.

**Read-only and passive.** The integration connects as a TCP client to the factory USR-W600 Wi-Fi module's **Socket A** (TCP server, port 8899, transparent) and only listens. It sends nothing to the pump. Socket B keeps talking to `www.myheatpump.com:18899`, so the vendor cloud and app keep working.

Tested unit: ES indoor controller AWC6/19-R32-M with a 15 kW monobloc (portal model "ACW19"), panel software 218, USR-W600 web V2.4.3 / firmware V3.0.0, UART 115200 8N1.

## Protocol (observed 2026-11-29)

The panel pushes frames on its own; Socket A gets a copy of everything the UART sends.

```
AA 55 | identity (8 B) | length (2 B, LE) | type (1 B) | 00 00 | payload: float32 LE × n | CRC (2 B, LE) | 3A
```

- identity = `01` + the W600 MAC address + `01` (private: redact in diagnostics, anonymise in test fixtures).
- payload = `frame[15:-3]`; `length` counts the type byte, the two reserved bytes and the payload.
- CRC = CRC16/Modbus over `frame[2:-3]` (identity … payload).
- Decoder: `custom_components/amitime_local/protocol.py` (no HA imports). Tests build frames from real values with an anonymised identity (`tests/frames.py`); `test_local_captures_decode_cleanly` also runs over `captures/*.bin` when present.
- type 1 = live values, 45 floats, every 10 s. type 2 = settings, 138 floats, every 60 s (sent right after a live frame).
- With the cloud blocked, the pump keeps sending normally and adds a live + settings pair about every 29.5 s (unacknowledged resend). The portal shows the unit offline after ~10 min. So no cloud/ACK emulation is needed.
- Cloud → pump replies (`55 AA`, types 3/4 ACK, 6/7 request, 5 write) are documented by SectorTll/es-heatpump-local `docs/PROTOCOL.md`; they are not visible on Socket A and this integration never sends them.

## Architecture

- `protocol.py`: `FrameDecoder` / `parse_frame` (see above). `Frame.values` are the cleaned floats, `Frame.raw` the same payload as u32 words (for the fault words idx 0 and 1). No HA imports.
- `faults.py`: fault bits → panel codes and severity. `VERIFIED` holds observed (word, bit) → code (S05, S07); every other bit is a guess (word 0: E = bit − 12, word 1: S = bit − 13), labelled with `?`. `CODES` = E01–E19 and S01–S12 with name and severity from the ES installation manual R32 V8 v3.1, Appendix A (`reference/`, not in git). No HA imports.
- `client.py`: `async_probe()` (config flow: connect, wait for the first frame, return it for the MAC) and `W600Listener.run()` (keeps Socket A open, reconnects with growing delays, renews the connection after `IDLE_TIMEOUT` of silence, logs only the first failure in a row as a warning). **Never writes to the socket**: tests assert the fake server received nothing. No HA imports.
- `coordinator.py`: `AmitimeCoordinator` (push). Frames call `async_set_updated_data`; identical repeats only refresh timestamps. The 30 s update interval only fires when frames stop and fails once live data is older than `STALE_AFTER` (60 s). Frames whose MAC differs from the entry's unique ID are counted and ignored.
- Socket A takes several clients at once (verified 2026-11-29: the integration's client next to a sniffer, both got every frame).
- Tests: `tests/conftest.py` has `FakeSocketA`, a real TCP server on 127.0.0.1 (`socket_enabled` fixture, HA's test plugin blocks sockets otherwise).

## Live frame map (type 1), from portal screenshots

| idx | portal | meaning | unit |
|---|---|---|---|
| 0 | – | fault word (E group?), **raw u32** (as float32 a denormal): `0x00060000` (bits 17, 18) while the panel showed E05 + E06 on 2026-12-12, 0 in all 1033 frames of 2026-11-29 | – |
| 1 | – | fault word (S group), raw u32: `0x00040000` (bit 18) during S05 (outdoor unit switched off on purpose, 2026-12-13), `0x00100000` (bit 20) during S07 (2026-12-15), 0 otherwise | – |
| 2 | Unit Current Working Mode | 0 standby, 1 hot water, 2 heating (cooling: not seen yet) | – |
| 3 | – (openHAB "ElecInt") | electric heater on: 1 exactly while the AH run time (42) counted up, 16:09–16:19 on 2026-11-29 | – |
| 4 | – | number of active E faults (hypothesis): 2 with E05 + E06 on 2026-12-12, stayed 0 during S05, else 0 | – |
| 5 / 6 / 7 | Tuo / Tui / Tup | water outlet / inlet / after plate HX | °C |
| 8 / 9 | TW / TC | DHW tank / heating-cooling water | °C |
| 10 / 11 / 12 | TV1 / TV2 / TR | after mixing valve 1 / 2, room | °C |
| 21 | Comp. Speed | compressor frequency | Hz |
| 22 | Open | EEV opening | steps |
| 23 / 24 | Pd / Ps | discharge / suction pressure | bar |
| 25 | Ta | ambient | °C |
| 26 / 27 / 28 | Td / Ts / Tp | discharge / suction / outdoor coil | °C |
| 29 / 30 | Fan 1 / 2 | fan speed | rpm |
| 31 | – | compressor current | A |
| 32 | Voltage | supply voltage | V |
| 34 / 35 / 36 | Pump P0 / P1 / P2 | pump status 0/1 (P0 drops briefly on a mode change) | – |
| 37 | Set Temperature | active setpoint | °C |
| 38 | Software Version | panel software | – |
| 39 | Calculated Comp. Speed | compressor control level 0–10 | – |
| 40 / 41 | – | superheat values per SectorTll (unverified) | K |
| 42 / 43 / 44 | AH / HWTBH / HBH working time | heater run times | min |

## Still unverified

- Fault bit ↔ panel code: the per-word guess (word 0: E = bit − 12, word 1: S = bit − 13) fits E05/E06, S05 and S07 (S07 = w1:20 was predicted, then seen on 2026-12-15). A single formula across words is wrong (bit 18 = E06? in word 0, S05 in word 1). P and F codes: no word known (candidates: live idx 13–15, 17–19, all 0 in the captures). Verified: w1:18 = S05, w1:20 = S07 (each a single fault). Unconfirmed: which of w0:17 / w0:18 is E05 and which E06 (seen together). One word per code group (0 = E, 1 = S) is a hypothesis. Idx 4 counts E faults only (hypothesis; S05 was not counted).
- During S05 the outdoor-unit values (idx 23–28, 32) freeze at their last value instead of going to 0; idx 39–41 changed when the unit came back.
- Working mode value for cooling (2 = heating and 1 = hot water verified on 2026-11-29 at the end of a hot water cycle).
- Fields 16 (follows P0), 20 (always 1, openHAB "Thermostat"?), 33 (goes 1 about 6 min before each defrost and 0 in its middle, seen twice: "defrost pending"?), 40, 41; pressures gauge vs. absolute.
- Defrost: no flag found; the mode stays 2. `binary_sensor.py` derives it from compressor > 0 Hz + fan 1 = 0 + expansion valve = 0, which matched exactly the two defrosts in 2.5 h on 2026-11-29 (16:50:11–16:51:40 and 18:11:52–18:13:12; Tp −3.5 → +38 °C, outlet below inlet) and nothing else.
- The openHAB thread's partial map matches indices 0–12 and is one higher from the frequency on (their 22 = our 21); their firmware probably had one more value or a single fan.
- Settings frame (type 2) labels: map against SectorTll `docs/FIELDS.md` and the portal's parameter pages.

## Related projects

- WombatFirst220/ha-es-heatpump (MIT): cloud via myheatpump.com, read + write.
- SectorTll/es-heatpump-local (MIT): local, W600 Socket B redirected to HA (cloud lost), sends ACKs. Protocol doc and field dictionary.
- ChrisMechanic/heiko-thermal-ha: local via Socket A, Polish, **no licence: do not copy code**.

## Dev environment

```bash
scripts/setup                      # .venv (tests) + .venv-dev (HA for the dev instance)
scripts/simulator.py captures/X.bin [--speed 10]   # fake W600 Socket A on 127.0.0.1:8899
scripts/develop                    # HA on http://localhost:8124 with the integration linked in
.venv/bin/pytest --cov
```

Never commit raw captures (they contain the module's MAC; `captures/` and `*.bin` are gitignored) or myheatpump.com screenshots (the header shows the owner's name and the MAC).

## Ideas after 0.1.0

- Optional config: electrical power entity + flow → thermal power and COP sensors (like WombatFirst220 does). The pump does not measure the flow; AWC15 nominal is ~2.6 m³/h per the ES datasheet quoted by WombatFirst220.
