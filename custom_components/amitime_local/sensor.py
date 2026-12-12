"""Sensors from the live frame (type 1).

Indices are positions in the frame's float list, verified against the
myheatpump.com portal on panel software 218 (see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    REVOLUTIONS_PER_MINUTE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AmitimeConfigEntry
from .entity import AmitimeEntity
from .protocol import LIVE_FAULT_BITS, LIVE_FAULT_COUNT

PARALLEL_UPDATES = 0

# Panel value → state. Cooling has not been seen yet; unknown values read as None.
WORKING_MODES = {0: "standby", 1: "hot_water", 2: "heating"}

# Panel fault code for a set bit, guessed from one incident (bits 17 and 18 with
# E05 and E06 shown on 2026-12-12). Only a guess until a different fault confirms it.
FAULT_CODE_BIT_OFFSET = 12


def _set_bits(word: int) -> list[int]:
    return [bit for bit in range(32) if word >> bit & 1]


def _fault_attributes(word: int) -> dict[str, Any]:
    bits = _set_bits(word)
    return {
        "bits": bits,
        "codes_guess": [
            f"E{bit - FAULT_CODE_BIT_OFFSET:02d}"
            for bit in bits
            if bit > FAULT_CODE_BIT_OFFSET
        ],
    }


@dataclass(frozen=True, kw_only=True)
class AmitimeSensorEntityDescription(SensorEntityDescription):
    """A value at a fixed position in the live frame."""

    index: int
    value_fn: Callable[[float], float | int | str | None] = lambda v: v
    # Read the position as a raw u32 word (bit fields) instead of a float.
    raw: bool = False
    attributes_fn: Callable[[int], Mapping[str, Any]] | None = None


def _temperature(
    key: str, index: int, *, enabled: bool = True
) -> AmitimeSensorEntityDescription:
    return AmitimeSensorEntityDescription(
        key=key,
        translation_key=key,
        index=index,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_registry_enabled_default=enabled,
    )


def _run_time(key: str, index: int) -> AmitimeSensorEntityDescription:
    return AmitimeSensorEntityDescription(
        key=key,
        translation_key=key,
        index=index,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        value_fn=int,
    )


def _pressure(key: str, index: int) -> AmitimeSensorEntityDescription:
    return AmitimeSensorEntityDescription(
        key=key,
        translation_key=key,
        index=index,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
    )


def _fan(key: str, index: int) -> AmitimeSensorEntityDescription:
    return AmitimeSensorEntityDescription(
        key=key,
        translation_key=key,
        index=index,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=int,
    )


SENSOR_DESCRIPTIONS: tuple[AmitimeSensorEntityDescription, ...] = (
    AmitimeSensorEntityDescription(
        key="working_mode",
        translation_key="working_mode",
        index=2,
        device_class=SensorDeviceClass.ENUM,
        options=list(WORKING_MODES.values()),
        value_fn=lambda v: WORKING_MODES.get(int(v)),
    ),
    _temperature("water_outlet_temperature", 5),
    _temperature("water_inlet_temperature", 6),
    _temperature("refrigerant_liquid_temperature", 7, enabled=False),
    _temperature("hot_water_temperature", 8),
    _temperature("heating_water_temperature", 9),
    _temperature("mixing_valve_1_temperature", 10),
    _temperature("mixing_valve_2_temperature", 11),
    _temperature("room_temperature", 12),
    _temperature("target_temperature", 37),
    _temperature("outdoor_temperature", 25),
    AmitimeSensorEntityDescription(
        key="compressor_frequency",
        translation_key="compressor_frequency",
        index=21,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        value_fn=int,
    ),
    AmitimeSensorEntityDescription(
        key="compressor_current",
        translation_key="compressor_current",
        index=31,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
    ),
    AmitimeSensorEntityDescription(
        key="compressor_level",
        translation_key="compressor_level",
        index=39,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=int,
    ),
    AmitimeSensorEntityDescription(
        key="supply_voltage",
        translation_key="supply_voltage",
        index=32,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        value_fn=int,
    ),
    _fan("fan_1_speed", 29),
    _fan("fan_2_speed", 30),
    AmitimeSensorEntityDescription(
        key="expansion_valve_opening",
        translation_key="expansion_valve_opening",
        index=22,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=int,
    ),
    _pressure("discharge_pressure", 23),
    _pressure("suction_pressure", 24),
    _temperature("discharge_temperature", 26),
    _temperature("suction_temperature", 27),
    _temperature("outdoor_coil_temperature", 28),
    _run_time("electric_heater_run_time", 42),
    _run_time("hot_water_heater_run_time", 43),
    _run_time("heating_heater_run_time", 44),
    AmitimeSensorEntityDescription(
        key="active_faults",
        translation_key="active_faults",
        index=LIVE_FAULT_COUNT,
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=int,
    ),
    AmitimeSensorEntityDescription(
        key="fault_bits",
        translation_key="fault_bits",
        index=LIVE_FAULT_BITS,
        entity_category=EntityCategory.DIAGNOSTIC,
        raw=True,
        value_fn=lambda word: f"0x{int(word):08X}",
        attributes_fn=_fault_attributes,
    ),
    AmitimeSensorEntityDescription(
        key="panel_software",
        translation_key="panel_software",
        index=38,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda v: str(int(v)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AmitimeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a sensor for every known live value."""
    coordinator = entry.runtime_data
    async_add_entities(AmitimeSensor(coordinator, desc) for desc in SENSOR_DESCRIPTIONS)


class AmitimeSensor(AmitimeEntity, SensorEntity):
    """One value from the live frame."""

    entity_description: AmitimeSensorEntityDescription

    @property
    def native_value(self) -> float | int | str | None:
        desc = self.entity_description
        value = self._raw(desc.index) if desc.raw else self._value(desc.index)
        return None if value is None else desc.value_fn(value)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        desc = self.entity_description
        if desc.attributes_fn is None:
            return None
        word = self._raw(desc.index)
        return None if word is None else desc.attributes_fn(word)
