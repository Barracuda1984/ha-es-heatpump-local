#!/usr/bin/env python3
"""Fake USR-W600 Socket A: replay captured heat pump frames to TCP clients.

Usage: scripts/simulator.py CAPTURE.bin [--host 127.0.0.1] [--port 8899] [--speed 1]

CAPTURE.bin is raw bytes read from a real W600 Socket A (captures/ is local
only, the frames carry the device MAC). Live frames (type 1) are sent every
10 s and settings frames (type 2) every 60 s, like the real pump, cycling
through the capture. Data received from clients is logged and discarded:
the real Socket A would pass it to the pump's serial line.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import logging
from pathlib import Path

LIVE, SETTINGS = 1, 2
HEADER, TRAILER = 12, 3  # AA 55 + 8-byte identity + LE length / CRC16 + 3A

_LOGGER = logging.getLogger("simulator")


def split_frames(data: bytes) -> dict[int, list[bytes]]:
    """Split a raw capture into complete frames, grouped by frame type."""
    frames: dict[int, list[bytes]] = {}
    i = 0
    while (i := data.find(b"\xaa\x55", i)) != -1:
        if len(data) < i + HEADER + 1:
            break
        length = int.from_bytes(data[i + 10 : i + 12], "little")
        end = i + HEADER + length + TRAILER
        if end > len(data) or data[end - 1] != 0x3A:
            i += 2
            continue
        frame = data[i:end]
        frames.setdefault(frame[12], []).append(frame)
        i = end
    return frames


class Broadcaster:
    """Send frames to every connected client."""

    def __init__(self) -> None:
        self.writers: set[asyncio.StreamWriter] = set()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        _LOGGER.info("client connected: %s", peer)
        self.writers.add(writer)
        try:
            while data := await reader.read(4096):
                _LOGGER.warning("client %s sent %d bytes (ignored): %s", peer, len(data), data.hex())
        except ConnectionError:
            pass
        finally:
            self.writers.discard(writer)
            writer.close()
            _LOGGER.info("client disconnected: %s", peer)

    async def send(self, frame: bytes) -> None:
        for writer in list(self.writers):
            try:
                writer.write(frame)
                await writer.drain()
            except ConnectionError:
                self.writers.discard(writer)


async def run(args: argparse.Namespace) -> None:
    frames = split_frames(Path(args.capture).read_bytes())
    if not frames.get(LIVE):
        raise SystemExit(f"no live frames in {args.capture}")
    _LOGGER.info("loaded %s", {t: len(f) for t, f in frames.items()})
    live = itertools.cycle(frames[LIVE])
    settings = itertools.cycle(frames.get(SETTINGS, []))

    hub = Broadcaster()
    server = await asyncio.start_server(hub.handle, args.host, args.port)
    _LOGGER.info("listening on %s:%d", args.host, args.port)
    async with server:
        for tick in itertools.count():
            if frames.get(SETTINGS) and tick % 6 == 0:
                await hub.send(next(settings))
            await hub.send(next(live))
            await asyncio.sleep(10 / args.speed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8899)
    parser.add_argument("--speed", type=float, default=1.0, help="time factor, 10 = ten times faster")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
