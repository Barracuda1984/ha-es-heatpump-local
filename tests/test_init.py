"""End-to-end: set up the entry against a fake Socket A and check the entities."""

from __future__ import annotations

import asyncio
import math
from dataclasses import replace
from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.amitime_local.const import CONF_HOST, CONF_PORT, DOMAIN
from custom_components.amitime_local.sensor import SENSOR_DESCRIPTIONS

from .conftest import FakeSocketA
from .frames import (
    LIVE_FRAME,
    LIVE_VALUES,
    MAC,
    SETTINGS_FRAME,
    build_fault_frame,
    build_frame,
)


@pytest.fixture
async def entry(hass: HomeAssistant, socket_a: FakeSocketA) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Heat pump",
        unique_id=MAC,
        data={CONF_HOST: "127.0.0.1", CONF_PORT: socket_a.port},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async with asyncio.timeout(2):
        await socket_a.connected.wait()
    return entry


async def _push(hass: HomeAssistant, socket_a: FakeSocketA, frame: bytes) -> None:
    await socket_a.send(frame)
    for _ in range(100):
        await asyncio.sleep(0.01)
        await hass.async_block_till_done()
        if hass.states.get("sensor.heat_pump_water_outlet_temperature").state != STATE_UNAVAILABLE:
            break


async def test_unavailable_until_first_frame(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.heat_pump_water_outlet_temperature").state == STATE_UNAVAILABLE


async def test_live_frame_sets_states(
    hass: HomeAssistant, entry: MockConfigEntry, socket_a: FakeSocketA
) -> None:
    await _push(hass, socket_a, LIVE_FRAME)
    expect = {
        "sensor.heat_pump_working_mode": "hot_water",
        "sensor.heat_pump_water_outlet_temperature": "53.87",
        "sensor.heat_pump_hot_water_temperature": "40.0",
        "sensor.heat_pump_heating_water_temperature": "33.01",
        "sensor.heat_pump_outdoor_temperature": "-0.42",
        "sensor.heat_pump_target_temperature": "48.0",
        "sensor.heat_pump_compressor_frequency": "69",
        "sensor.heat_pump_compressor_current": "8.8",
        "sensor.heat_pump_supply_voltage": "234",
        "sensor.heat_pump_fan_1_speed": "638",
        "sensor.heat_pump_discharge_pressure": "33.7",
        "sensor.heat_pump_panel_software": "218",
        "binary_sensor.heat_pump_pump_p0": STATE_ON,
        "binary_sensor.heat_pump_pump_p1": STATE_ON,
        "binary_sensor.heat_pump_pump_p2": STATE_OFF,
        "binary_sensor.heat_pump_electric_heater": STATE_OFF,
        "binary_sensor.heat_pump_defrost": STATE_OFF,
        "binary_sensor.heat_pump_fault": STATE_OFF,
        "sensor.heat_pump_active_faults": "0",
        "sensor.heat_pump_fault_bits": "0x00000000 0x00000000",
        "binary_sensor.heat_pump_outdoor_unit_communication": STATE_ON,
        "sensor.heat_pump_fault_severity": "none",
    }
    for entity_id, state in expect.items():
        assert hass.states.get(entity_id).state == state, entity_id
    # Run times are stored in minutes and shown in hours.
    assert float(hass.states.get("sensor.heat_pump_electric_heater_run_time").state) == pytest.approx(
        9158 / 60, abs=0.05
    )


async def test_disabled_by_default(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    registry = er.async_get(hass)
    disabled = {
        e.unique_id.removeprefix(f"{MAC}_")
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.disabled_by
    }
    assert disabled == {"refrigerant_liquid_temperature"}
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == len(
        SENSOR_DESCRIPTIONS
    ) + 7


async def test_unknown_mode_and_missing_values(
    hass: HomeAssistant, entry: MockConfigEntry, socket_a: FakeSocketA
) -> None:
    values = list(LIVE_VALUES)
    values[2] = 7.0  # not a known mode
    values[5] = float("nan")
    values[34] = float("nan")
    await socket_a.send(build_frame(1, tuple(values)))
    for _ in range(100):
        await asyncio.sleep(0.01)
        await hass.async_block_till_done()
        if hass.states.get("sensor.heat_pump_outdoor_temperature").state != STATE_UNAVAILABLE:
            break
    assert hass.states.get("sensor.heat_pump_working_mode").state == "unknown"
    assert hass.states.get("sensor.heat_pump_water_outlet_temperature").state == "unknown"
    assert hass.states.get("binary_sensor.heat_pump_pump_p0").state == "unknown"


@pytest.mark.parametrize(
    ("changes", "heater", "defrost"),
    [
        # Hot water with the electric heater (16:15 on 2026-11-29).
        ({3: 1.0}, STATE_ON, STATE_OFF),
        # Defrost (16:51:01): compressor 60 Hz, fan stopped, expansion valve shut.
        ({21: 60.0, 29: 0.0, 22: 0.0}, STATE_OFF, STATE_ON),
        # Compressor stopped, fan already stopped: not a defrost.
        ({21: 0.0, 29: 0.0, 22: 0.0}, STATE_OFF, STATE_OFF),
        # Fan stopped but the valve still open: not a defrost.
        ({21: 30.0, 29: 0.0, 22: 296.0}, STATE_OFF, STATE_OFF),
        # Missing value: unknown.
        ({21: float("nan"), 29: 0.0}, STATE_OFF, "unknown"),
    ],
)
async def test_heater_and_defrost(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    socket_a: FakeSocketA,
    changes: dict[int, float],
    heater: str,
    defrost: str,
) -> None:
    values = list(LIVE_VALUES)
    for index, value in changes.items():
        values[index] = value
    await _push(hass, socket_a, build_frame(1, tuple(values)))
    assert hass.states.get("binary_sensor.heat_pump_electric_heater").state == heater
    assert hass.states.get("binary_sensor.heat_pump_defrost").state == defrost


@pytest.mark.parametrize(
    ("words", "count", "fault", "outdoor", "bits", "codes", "level"),
    [
        # 2026-12-12: E05 + E06 on the panel. Which bit is which code is not known yet.
        (
            (0x00060000, 0), 2.0, STATE_ON, STATE_ON,
            ["w0:17", "w0:18"], ["E05?", "E06?"], "compressor_stops",
        ),
        # 2026-12-13: S05, outdoor unit switched off. Not counted in idx 4.
        ((0, 0x00040000), 0.0, STATE_ON, STATE_OFF, ["w1:18"], ["S05"], "unit_stops"),
        # The count alone is a fault too, of unknown kind.
        ((0, 0), 1.0, STATE_ON, STATE_ON, [], [], "unidentified"),
        # A bit outside the code table.
        ((0, 0x00000020), 0.0, STATE_ON, STATE_ON, ["w1:5"], ["w1:5 (unknown)"], "unidentified"),
        # Count missing: the fault words alone decide.
        ((0, 0x00040000), float("nan"), STATE_ON, STATE_OFF, ["w1:18"], ["S05"], "unit_stops"),
        ((0, 0), float("nan"), "unknown", STATE_ON, [], [], "unknown"),  # no data, not a level
    ],
)
async def test_faults(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    socket_a: FakeSocketA,
    words: tuple[int, int],
    count: float,
    fault: str,
    outdoor: str,
    bits: list[str],
    codes: list[str],
    level: str,
) -> None:
    await _push(hass, socket_a, build_fault_frame(*words, count))
    assert hass.states.get("binary_sensor.heat_pump_fault").state == fault
    assert hass.states.get("binary_sensor.heat_pump_outdoor_unit_communication").state == outdoor
    fault_bits = hass.states.get("sensor.heat_pump_fault_bits")
    assert fault_bits.state == f"0x{words[0]:08X} 0x{words[1]:08X}"
    assert fault_bits.attributes["words"] == {
        "0": f"0x{words[0]:08X}",
        "1": f"0x{words[1]:08X}",
    }
    assert fault_bits.attributes["bits"] == bits
    assert fault_bits.attributes["codes"] == codes
    assert [f["bit"] for f in fault_bits.attributes["faults"]] == bits
    assert hass.states.get("sensor.heat_pump_fault_severity").state == level
    expected_count = "unknown" if math.isnan(count) else str(int(count))
    assert hass.states.get("sensor.heat_pump_active_faults").state == expected_count


async def test_fault_entities_are_diagnostic_except_the_flag(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    assert registry.async_get("binary_sensor.heat_pump_fault").entity_category is None
    for entity_id in (
        "sensor.heat_pump_active_faults",
        "sensor.heat_pump_fault_bits",
        "binary_sensor.heat_pump_outdoor_unit_communication",
    ):
        assert registry.async_get(entity_id).entity_category is EntityCategory.DIAGNOSTIC


async def test_stale_data_makes_entities_unavailable(
    hass: HomeAssistant, entry: MockConfigEntry, socket_a: FakeSocketA
) -> None:
    """Timing is covered in test_coordinator; here only the effect on the entities."""
    await _push(hass, socket_a, LIVE_FRAME)
    coordinator = entry.runtime_data
    coordinator.data = replace(
        coordinator.data, live_updated=dt_util.utcnow() - timedelta(seconds=61)
    )
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heat_pump_water_outlet_temperature").state == STATE_UNAVAILABLE


async def test_diagnostics_redacted(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    socket_a: FakeSocketA,
    hass_client: ClientSessionGenerator,
) -> None:
    await _push(hass, socket_a, LIVE_FRAME + SETTINGS_FRAME)
    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diag["entry"]["unique_id"] == "**REDACTED**"
    assert diag["entry"]["title"] == "**REDACTED**"
    assert diag["entry"]["data"][CONF_HOST] == "**REDACTED**"
    assert diag["connection"]["connected"] is True
    assert diag["connection"]["frames"] == 2
    assert diag["live"] == list(LIVE_VALUES)
    assert diag["live_fault_words"] == {"0": "0x00000000", "1": "0x00000000"}
    assert len(diag["settings"]) == 138
    assert MAC not in str(diag)


async def test_unload_closes_connection_without_writing(
    hass: HomeAssistant, entry: MockConfigEntry, socket_a: FakeSocketA
) -> None:
    await _push(hass, socket_a, LIVE_FRAME)
    listener = entry.runtime_data.listener
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not listener.connected
    assert socket_a.received == b""
