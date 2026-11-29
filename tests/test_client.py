"""Tests for the Socket A client (no Home Assistant needed)."""

from __future__ import annotations

import asyncio
import socket

import pytest

from custom_components.amitime_local.client import CannotConnect, NoData, W600Listener, async_probe
from custom_components.amitime_local.protocol import Frame

from .conftest import FakeSocketA
from .frames import LIVE_FRAME, MAC, SETTINGS_FRAME


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def _wait_for(condition, timeout: float = 2.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


async def test_probe_returns_first_frame(socket_a: FakeSocketA) -> None:
    probe = asyncio.create_task(async_probe("127.0.0.1", socket_a.port, 2))
    await socket_a.connected.wait()
    await socket_a.send(b"junk" + LIVE_FRAME[:50])
    await socket_a.send(LIVE_FRAME[50:])
    frame = await probe
    assert frame.mac == MAC
    assert frame.frame_type == 1
    assert socket_a.received == b""


async def test_probe_cannot_connect(socket_enabled: None) -> None:
    with pytest.raises(CannotConnect):
        await async_probe("127.0.0.1", _free_port(), 1)


async def test_probe_no_data(socket_a: FakeSocketA) -> None:
    with pytest.raises(NoData, match="no frame"):
        await async_probe("127.0.0.1", socket_a.port, 0.2)


async def test_probe_connection_closed(socket_a: FakeSocketA) -> None:
    probe = asyncio.create_task(async_probe("127.0.0.1", socket_a.port, 2))
    await socket_a.connected.wait()
    await socket_a.drop_clients()
    with pytest.raises(NoData):
        await probe


async def test_probe_connection_reset(socket_a: FakeSocketA, monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken_read(self, n: int) -> bytes:
        raise ConnectionResetError("reset")

    monkeypatch.setattr(asyncio.StreamReader, "read", broken_read)
    with pytest.raises(NoData, match="connection lost"):
        await async_probe("127.0.0.1", socket_a.port, 2)


def _listener(port: int, frames: list[Frame], idle: float = 5.0) -> W600Listener:
    return W600Listener(
        "127.0.0.1", port, frames.append, idle_timeout=idle, reconnect_delays=(0.01, 0.05)
    )


async def test_listener_passes_frames_and_never_writes(socket_a: FakeSocketA) -> None:
    frames: list[Frame] = []
    listener = _listener(socket_a.port, frames)
    task = asyncio.create_task(listener.run())
    try:
        await socket_a.connected.wait()
        await socket_a.send(LIVE_FRAME + SETTINGS_FRAME[:100])
        await socket_a.send(SETTINGS_FRAME[100:])
        await _wait_for(lambda: len(frames) == 2)
        assert [f.frame_type for f in frames] == [1, 2]
        assert listener.connected
        assert listener.last_frame_monotonic is not None
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0.05)  # let the server read anything the client might have sent
    assert socket_a.received == b""
    assert not listener.connected


async def test_listener_reconnects_after_close(socket_a: FakeSocketA) -> None:
    frames: list[Frame] = []
    listener = _listener(socket_a.port, frames)
    task = asyncio.create_task(listener.run())
    try:
        await socket_a.connected.wait()
        await socket_a.send(LIVE_FRAME[:60])  # cut off by the disconnect
        await asyncio.sleep(0.05)
        await socket_a.drop_clients()
        await socket_a.connected.wait()
        await socket_a.send(LIVE_FRAME)
        await _wait_for(lambda: len(frames) == 1)
        assert listener.connects == 2
        assert listener.last_error == "connection closed by the module"
        assert listener.decoder.errors == 0  # the partial frame was dropped on reconnect
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_listener_reconnects_when_silent(socket_a: FakeSocketA) -> None:
    listener = _listener(socket_a.port, [], idle=0.1)
    task = asyncio.create_task(listener.run())
    try:
        await _wait_for(lambda: listener.connects >= 2)
        assert listener.last_error == "no data for 0 s"
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_listener_retries_when_module_unreachable(
    socket_enabled: None, caplog: pytest.LogCaptureFixture
) -> None:
    listener = _listener(_free_port(), [])
    task = asyncio.create_task(listener.run())
    try:
        await asyncio.sleep(0.3)
        assert listener.connects == 0
        assert listener.last_error
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1  # repeats are logged at debug level only
