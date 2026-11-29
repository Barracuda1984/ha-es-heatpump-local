"""Read-only TCP client for the USR-W600's Socket A.

No Home Assistant imports: the module is tested on its own.

The heat pump panel pushes its frames through the Wi-Fi module; Socket A
(TCP server, port 8899 by default) hands a copy of them to every connected
client. This client only reads. It never writes a byte to the socket,
because anything written there would go straight to the panel's serial line.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
import logging
import time

from .protocol import MIN_VALUES, Frame, FrameDecoder

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 10.0
READ_SIZE = 4096
RECONNECT_DELAYS = (1.0, 5.0, 15.0, 30.0, 60.0)


class CannotConnect(Exception):
    """The Wi-Fi module did not accept a TCP connection."""


class NoData(Exception):
    """Connected, but no valid frame arrived in time."""


async def _open(host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    try:
        return await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)
    except (OSError, TimeoutError) as err:
        raise CannotConnect(f"{host}:{port}: {err or type(err).__name__}") from err


async def _close(writer: asyncio.StreamWriter) -> None:
    writer.close()
    with contextlib.suppress(OSError, TimeoutError):
        await asyncio.wait_for(writer.wait_closed(), 2)


async def async_probe(host: str, port: int, timeout: float) -> Frame:
    """Connect, wait for the first complete frame, disconnect and return it.

    Used by the config flow to check the address and learn the module's MAC.
    """
    reader, writer = await _open(host, port)
    decoder = FrameDecoder()
    try:
        async with asyncio.timeout(timeout):
            while data := await reader.read(READ_SIZE):
                for frame in decoder.feed(data):
                    if frame.frame_type in MIN_VALUES:
                        return frame
    except TimeoutError:
        pass
    except OSError as err:
        raise NoData(f"connection lost: {err}") from err
    finally:
        await _close(writer)
    raise NoData(f"no frame within {timeout:.0f} s ({decoder.errors} invalid)")


class W600Listener:
    """Keep a connection to Socket A open and pass every frame to a callback.

    ``run()`` loops until cancelled: on connection errors, a closed socket or
    ``idle_timeout`` seconds of silence it closes the connection and reconnects
    with a growing delay.
    """

    def __init__(
        self,
        host: str,
        port: int,
        on_frame: Callable[[Frame], None],
        *,
        idle_timeout: float,
        reconnect_delays: tuple[float, ...] = RECONNECT_DELAYS,
    ) -> None:
        self.host = host
        self.port = port
        self._on_frame = on_frame
        self._idle_timeout = idle_timeout
        self._delays = reconnect_delays
        self.decoder = FrameDecoder()
        self.connected = False
        self.connects = 0
        self.last_error: str | None = None
        self.last_frame_monotonic: float | None = None

    async def run(self) -> None:
        """Receive frames until cancelled."""
        failures = 0
        while True:
            try:
                await self._session()
                failures = 0  # the connection worked; start the delays from the beginning
            except (CannotConnect, OSError, TimeoutError) as err:
                self._lost(str(err) or type(err).__name__, failures)
                failures += 1
            else:
                self._lost("connection closed by the module", failures)
            await asyncio.sleep(self._delays[min(failures, len(self._delays) - 1)])

    async def _session(self) -> None:
        reader, writer = await _open(self.host, self.port)
        self.connected = True
        self.connects += 1
        self.decoder.reset()
        _LOGGER.info("Connected to %s:%s", self.host, self.port)
        try:
            while True:
                try:
                    async with asyncio.timeout(self._idle_timeout):
                        data = await reader.read(READ_SIZE)
                except TimeoutError as err:
                    raise TimeoutError(f"no data for {self._idle_timeout:.0f} s") from err
                if not data:
                    return
                for frame in self.decoder.feed(data):
                    self.last_frame_monotonic = time.monotonic()
                    self._on_frame(frame)
        finally:
            self.connected = False
            await _close(writer)

    def _lost(self, reason: str, failures: int) -> None:
        self.last_error = reason
        # Log the first failure in a row as a warning, the repeats only at debug.
        log = _LOGGER.warning if failures == 0 else _LOGGER.debug
        log("Connection to %s:%s lost or failed (%s), reconnecting", self.host, self.port, reason)
