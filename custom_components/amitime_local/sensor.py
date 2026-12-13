"""Sensors from the live frame (type 1).

Indices are positions in the frame's float list, verified against the
myheatpump.com portal on panel software 218 (see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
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

from .coordinator import AmitimeConfigEntry, HeatPumpData
from .entity import AmitimeEntity
from .faults import SEVERITIES, decode, severity
from .protocol import LIVE_FAULT_COUNT, LIVE_FAULT_WORDS

PARALLEL_UPDATES = 0

# Panel value → state. Cooling has not been seen yet; unknown values read as None.
WORKING_MODES = {0: "standby", 1: "hot_water", 2: "heating"}


def _raw(data: HeatPumpData) -> Sequence[int]:
    assert data.live_raw is not None  # the entity is unavailable without live data
    return data.live_raw


def _fault_words(data: HeatPumpData) -> str:
    raw = _raw(data)
    return " ".join(f"0x{raw[word]:08X}" for word in LIVE_FAULT_WORDS)


def _fault_attributes(data: HeatPumpData) -> dict[str, Any]:
    raw = _raw(data)
    faults = decode(raw)
    return {
        "words": {str(word): f"0x{raw[word]:08X}" for word in LIVE_FAULT_WORDS},
        "bits": [fault.bit_name for fault in faults],
        "codes": [fault.label for fault in faults],
        "faults": [fault.as_dict() for fault in faults],
    }


def _fault_severity(data: HeatPumpData) -> str | None:
    assert data.live is not None
    return severity(_raw(data), data.live[LIVE_FAULT_COUNT])


@dataclass(frozen=True, kw_only=True)
class AmitimeSensorEntityDescription(SensorEntityDescription):
    """A value at a fixed position in the live frame."""

    index: int
    value_fn: Callable[[float], float | int | str | None] = lambda v: v
    # From the whole live data (e.g. the raw fault words) instead of one float.
    data_fn: Callable[[HeatPumpData], str | None] | None = None
    attributes_fn: Callable[[HeatPumpData], Mapping[str, Any]] | None = None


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
        index=LIVE_FAULT_WORDS[0],  # not used: data_fn reads all fault words
        entity_category=EntityCategory.DIAGNOSTIC,
        data_fn=_fault_words,
        attributes_fn=_fault_attributes,
    ),
    AmitimeSensorEntityDescription(
        key="fault_severity",
        translation_key="fault_severity",
        index=LIVE_FAULT_COUNT,  # not used: data_fn reads the words and the count
        device_class=SensorDeviceClass.ENUM,
        options=list(SEVERITIES),
        data_fn=_fault_severity,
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
        if desc.data_fn is not None:
            return desc.data_fn(self.coordinator.data)
        value = self._value(desc.index)
        return None if value is None else desc.value_fn(value)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        desc = self.entity_description
        if desc.attributes_fn is None:
            return None
        return desc.attributes_fn(self.coordinator.data)
