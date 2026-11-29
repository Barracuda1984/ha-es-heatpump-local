"""Shared fixtures: a fake USR-W600 Socket A on localhost."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


class FakeSocketA:
    """TCP server that sends what the test queues and records what clients send."""

    def __init__(self) -> None:
        self.server: asyncio.Server | None = None
        self.port = 0
        self.writers: list[asyncio.StreamWriter] = []
        self.received = bytearray()
        self.connections = 0
        self.connected = asyncio.Event()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self.writers.append(writer)
        self.connected.set()
        try:
            while data := await reader.read(4096):
                self.received += data
        except ConnectionError:
            pass

    async def send(self, data: bytes) -> None:
        for writer in self.writers:
            if not writer.is_closing():
                writer.write(data)
                await writer.drain()

    async def drop_clients(self) -> None:
        self.connected.clear()
        for writer in self.writers:
            writer.close()
        self.writers.clear()

    async def stop(self) -> None:
        await self.drop_clients()
        if self.server:
            self.server.close()
            await self.server.wait_closed()


@pytest.fixture
async def socket_a(socket_enabled: None) -> AsyncGenerator[FakeSocketA]:
    """Fake Socket A; real TCP on 127.0.0.1 (HA's test plugin blocks sockets by default)."""
    server = FakeSocketA()
    await server.start()
    yield server
    await server.stop()
