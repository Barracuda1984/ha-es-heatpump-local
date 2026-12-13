"""Binary sensors from the live frame: pumps, electric heater, defrost, faults."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AmitimeConfigEntry, HeatPumpData
from .entity import AmitimeEntity
from .faults import OUTDOOR_COMMUNICATION_FAULT, is_set
from .protocol import LIVE_FAULT_COUNT, LIVE_FAULT_WORDS

PARALLEL_UPDATES = 0

Live = Sequence[float | None]

COMPRESSOR_FREQUENCY = 21
EXPANSION_VALVE = 22
FAN_1 = 29


def _flag(index: int) -> Callable[[HeatPumpData], bool | None]:
    def is_on(data: HeatPumpData) -> bool | None:
        value = _live(data)[index]
        return None if value is None else value != 0

    return is_on


def _live(data: HeatPumpData) -> Live:
    assert data.live is not None  # the entity is unavailable without live data
    return data.live


def _raw(data: HeatPumpData) -> Sequence[int]:
    assert data.live_raw is not None  # set together with the live values
    return data.live_raw


def _fault(data: HeatPumpData) -> bool | None:
    """Any fault word non-zero, or a non-zero fault count.

    The count only covers E faults: it stayed 0 during S05.
    """
    if any(_raw(data)[word] for word in LIVE_FAULT_WORDS):
        return True
    count = _live(data)[LIVE_FAULT_COUNT]
    return None if count is None else count > 0


def _outdoor_communication(data: HeatPumpData) -> bool:
    """Off while S05 (no serial link to the outdoor unit) is set."""
    return not is_set(_raw(data), OUTDOOR_COMMUNICATION_FAULT)


def _defrosting(data: HeatPumpData) -> bool | None:
    """Reverse-cycle defrost: compressor running, outdoor fan stopped, expansion valve shut.

    The panel keeps reporting the heating mode while it defrosts and no
    dedicated flag has been identified yet; this pattern matched the defrost
    seen on 2026-11-29 (outdoor coil from -3.5 to +38 °C, water outlet below inlet)
    and nothing else in two hours of data (compressor start and stop never
    have the fan stopped with the compressor running).
    """
    live = _live(data)
    values = (live[COMPRESSOR_FREQUENCY], live[FAN_1], live[EXPANSION_VALVE])
    if None in values:
        return None
    frequency, fan, valve = values
    return frequency > 0 and fan == 0 and valve == 0


@dataclass(frozen=True, kw_only=True)
class AmitimeBinarySensorEntityDescription(BinarySensorEntityDescription):
    """A state derived from the live frame."""

    is_on_fn: Callable[[HeatPumpData], bool | None]


BINARY_SENSOR_DESCRIPTIONS: tuple[AmitimeBinarySensorEntityDescription, ...] = (
    *(
        AmitimeBinarySensorEntityDescription(
            key=f"pump_{name}",
            translation_key=f"pump_{name}",
            device_class=BinarySensorDeviceClass.RUNNING,
            is_on_fn=_flag(index),
        )
        for name, index in (("p0", 34), ("p1", 35), ("p2", 36))
    ),
    AmitimeBinarySensorEntityDescription(
        key="electric_heater",
        translation_key="electric_heater",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=_flag(3),
    ),
    AmitimeBinarySensorEntityDescription(
        key="defrost",
        translation_key="defrost",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=_defrosting,
    ),
    AmitimeBinarySensorEntityDescription(
        key="fault",
        translation_key="fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=_fault,
    ),
    AmitimeBinarySensorEntityDescription(
        key="outdoor_unit_communication",
        translation_key="outdoor_unit_communication",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=_outdoor_communication,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AmitimeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        AmitimeBinarySensor(coordinator, desc) for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class AmitimeBinarySensor(AmitimeEntity, BinarySensorEntity):
    """A state from the live frame."""

    entity_description: AmitimeBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return None if data.live is None else self.entity_description.is_on_fn(data)
