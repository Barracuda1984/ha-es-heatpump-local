# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Read-only local integration for Amitime-made heat pumps (ES Energy Save, Heiko Thermal, Neoheat, …) through the USR-W600 Wi-Fi module's Socket A. Nothing is sent to the heat pump and the myheatpump.com cloud keeps working.
- Config flow: the module's address and port, checked by waiting for the first frame; the module's MAC address is the unique ID; reconfigure flow for a new address.
- Sensors: working mode, water outlet/inlet, hot water, heating water, mixing valve, room, target and outdoor temperatures, compressor frequency, current and level, supply voltage, fan speeds, expansion valve, refrigerant pressures and temperatures, heater run times, panel software.
- Binary sensors: circulation pumps P0–P2, electric heater, defrost.
- Fault entities: a Fault binary sensor (on while the panel reports a fault), and diagnostic sensors Active faults and Fault bits (the two raw fault words with the set bits, codes, names and severities).
- Fault severity sensor (No fault / Unit keeps working / Reduced operation / Compressor stops / Unit stops / Unidentified fault) and fault names, using the error table of the ES installation manual. S05 and S07 are verified; the other codes are guessed from the bit position and marked with `?`.
- Outdoor unit communication binary sensor (diagnostic): off while the panel shows S05; the outdoor values are frozen then.
- Entities become unavailable after 60 seconds without data and recover with the next frame.
- Diagnostics download with the raw live and settings values and the fault words in hex; address and MAC address redacted.
- English and Czech translations.
