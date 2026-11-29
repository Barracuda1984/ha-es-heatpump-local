"""Constants for the Amitime Local integration."""

from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "amitime_local"
LOGGER = logging.getLogger(__package__)

# Re-declared so client.py stays free of Home Assistant imports.
CONF_HOST = "host"
CONF_PORT = "port"

DEFAULT_PORT = 8899  # USR-W600 Socket A, factory setting

# The panel sends a live frame every 10 s (more often while the cloud is away).
IDLE_TIMEOUT = 60.0  # seconds without any byte before the connection is renewed
STALE_AFTER = timedelta(seconds=60)  # live data older than this makes entities unavailable
STALE_CHECK_INTERVAL = timedelta(seconds=30)
PROBE_TIMEOUT = 30.0  # seconds the config flow waits for the first frame
