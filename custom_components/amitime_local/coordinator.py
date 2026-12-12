"""Push coordinator: frames from the Wi-Fi module update the entities."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import W600Listener
from .const import (
    CONF_HOST,
    CONF_PORT,
    DOMAIN,
    IDLE_TIMEOUT,
    LOGGER,
    STALE_AFTER,
    STALE_CHECK_INTERVAL,
)
from .protocol import FRAME_TYPE_LIVE, FRAME_TYPE_SETTINGS, Frame

type AmitimeConfigEntry = ConfigEntry[AmitimeCoordinator]


@dataclass(frozen=True)
class HeatPumpData:
    """Latest values. Timestamps do not count for equality, so a repeated frame is not an update."""

    live: tuple[float | None, ...] | None = None
    live_raw: tuple[int, ...] | None = None  # the live payload as u32 words, for bit fields
    settings: tuple[float | None, ...] | None = None
    live_updated: datetime | None = field(default=None, compare=False)
    settings_updated: datetime | None = field(default=None, compare=False)


class AmitimeCoordinator(DataUpdateCoordinator[HeatPumpData]):
    """Hold the latest frames and tell the entities.

    Frames arrive whenever the panel sends them; ``async_set_updated_data``
    pushes them out. The update interval only matters when frames stop: then
    ``_async_update_data`` runs and fails once the live data is too old.
    """

    config_entry: AmitimeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AmitimeConfigEntry) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=STALE_CHECK_INTERVAL,
            always_update=False,
        )
        self.mac: str = entry.unique_id or ""
        self.listener = W600Listener(
            entry.data[CONF_HOST],
            entry.data[CONF_PORT],
            self._handle_frame,
            idle_timeout=IDLE_TIMEOUT,
        )
        self.data = HeatPumpData()
        self.foreign_frames = 0

    @callback
    def async_start(self) -> None:
        """Start listening; the task ends with the config entry."""
        self.config_entry.async_create_background_task(
            self.hass, self.listener.run(), f"{DOMAIN} listener {self.listener.host}"
        )

    @callback
    def _handle_frame(self, frame: Frame) -> None:
        if self.mac and frame.mac != self.mac:
            # Another unit on the same module would mix up the values.
            self.foreign_frames += 1
            return
        now = dt_util.utcnow()
        if frame.frame_type == FRAME_TYPE_LIVE:
            new = replace(self.data, live=frame.values, live_raw=frame.raw, live_updated=now)
        elif frame.frame_type == FRAME_TYPE_SETTINGS:
            new = replace(self.data, settings=frame.values, settings_updated=now)
        else:
            return
        if new == self.data and self.last_update_success:
            # Same values again (the panel repeats frames): keep the new
            # timestamps without waking up every entity.
            self.data = new
            return
        self.async_set_updated_data(new)

    async def _async_update_data(self) -> HeatPumpData:
        """Only runs when no frame came for a while: fail when the data is stale."""
        updated = self.data.live_updated
        if updated is None or dt_util.utcnow() - updated > STALE_AFTER:
            raise UpdateFailed(
                f"No data from the heat pump via {self.listener.host}:{self.listener.port}"
                + (f" ({self.listener.last_error})" if self.listener.last_error else "")
            )
        return self.data
