"""Amitime heat pumps (ES Energy Save, Heiko Thermal, Neoheat), read locally from the USR-W600."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import AmitimeConfigEntry, AmitimeCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: AmitimeConfigEntry) -> bool:
    """Start listening to the Wi-Fi module.

    No first refresh: the panel pushes its data, so entities stay unavailable
    until the first frame arrives (within 10 s normally).
    """
    coordinator = AmitimeCoordinator(hass, entry)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AmitimeConfigEntry) -> bool:
    """Unload; the listener task ends with the entry's background tasks."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
