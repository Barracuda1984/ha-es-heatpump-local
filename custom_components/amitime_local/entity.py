"""Base entity for Amitime Local."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AmitimeCoordinator


class AmitimeEntity(CoordinatorEntity[AmitimeCoordinator]):
    """An entity fed by the live frame."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AmitimeCoordinator, description: EntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        mac = coordinator.mac
        self._attr_unique_id = f"{mac}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_NETWORK_MAC, mac)},
            manufacturer="Amitime",
            model="Air/water heat pump",
            translation_key="heat_pump",
        )

    @property
    def available(self) -> bool:
        """Unavailable until the first live frame and while the data is stale."""
        return super().available and self.coordinator.data.live is not None

    def _value(self, index: int) -> float | None:
        live = self.coordinator.data.live
        return live[index] if live is not None and index < len(live) else None

    def _raw(self, index: int) -> int | None:
        raw = self.coordinator.data.live_raw
        return raw[index] if raw is not None and index < len(raw) else None
