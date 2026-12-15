"""Diagnostics: connection state and the raw frames, for bug and compatibility reports."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_HOST
from .coordinator import AmitimeConfigEntry
from .protocol import LIVE_FAULT_WORDS

TO_REDACT = {CONF_HOST, "title", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AmitimeConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry; the MAC and address are redacted."""
    coordinator = entry.runtime_data
    listener = coordinator.listener
    data = coordinator.data
    return async_redact_data(
        {
            "entry": {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
            },
            "connection": {
                "connected": listener.connected,
                "connects": listener.connects,
                "last_error": listener.last_error,
                "frames": listener.decoder.frames,
                "invalid_frames": listener.decoder.errors,
                "last_invalid_reason": listener.decoder.last_error,
                "foreign_frames": coordinator.foreign_frames,
            },
            "last_update_success": coordinator.last_update_success,
            "live_updated": data.live_updated and data.live_updated.isoformat(),
            "settings_updated": data.settings_updated and data.settings_updated.isoformat(),
            # Raw values by position: unmapped ones are what compatibility reports need.
            "live": list(data.live) if data.live is not None else None,
            # Bit fields, unreadable as the floats above.
            "live_fault_words": (
                {str(i): f"0x{data.live_raw[i]:08X}" for i in LIVE_FAULT_WORDS}
                if data.live_raw is not None
                else None
            ),
            "settings": list(data.settings) if data.settings is not None else None,
        },
        TO_REDACT,
    )
