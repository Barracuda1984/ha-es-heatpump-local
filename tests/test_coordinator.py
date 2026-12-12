"""Tests for the push coordinator."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant

from custom_components.amitime_local.const import CONF_HOST, CONF_PORT, DOMAIN
from custom_components.amitime_local.coordinator import AmitimeCoordinator
from custom_components.amitime_local.protocol import parse_frame

from .conftest import FakeSocketA
from .frames import IDENTITY, LIVE_FRAME, LIVE_VALUES, MAC, SETTINGS_FRAME, SETTINGS_VALUES, build_frame


def _coordinator(hass: HomeAssistant) -> AmitimeCoordinator:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "192.0.2.10", CONF_PORT: 8899}
    )
    entry.add_to_hass(hass)
    return AmitimeCoordinator(hass, entry)


async def test_frames_update_data(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    updates: list[None] = []
    coordinator.async_add_listener(lambda: updates.append(None))

    coordinator._handle_frame(parse_frame(LIVE_FRAME))
    assert coordinator.data.live == LIVE_VALUES
    assert coordinator.data.live_raw == parse_frame(LIVE_FRAME).raw
    assert coordinator.data.live_updated is not None
    assert coordinator.data.settings is None

    coordinator._handle_frame(parse_frame(SETTINGS_FRAME))
    assert coordinator.data.settings == SETTINGS_VALUES
    assert coordinator.data.settings_updated is not None
    assert len(updates) == 2


async def test_repeated_frame_does_not_wake_entities(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    updates: list[None] = []
    coordinator.async_add_listener(lambda: updates.append(None))

    coordinator._handle_frame(parse_frame(LIVE_FRAME))
    first = coordinator.data.live_updated
    coordinator._handle_frame(parse_frame(LIVE_FRAME))
    assert len(updates) == 1
    assert coordinator.data.live_updated >= first  # the timestamp still moves on


async def test_frames_from_another_unit_are_ignored(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    other = bytes(IDENTITY[:6]) + b"\x99" + IDENTITY[7:]
    coordinator._handle_frame(parse_frame(build_frame(1, LIVE_VALUES, other)))
    assert coordinator.data.live is None
    assert coordinator.foreign_frames == 1


async def test_unknown_frame_type_is_ignored(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    coordinator._handle_frame(parse_frame(build_frame(9, (1.0,))))
    assert coordinator.data.live is None
    assert coordinator.data.settings is None


async def test_stale_data_fails_and_recovers(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    coordinator = _coordinator(hass)
    coordinator.async_add_listener(lambda: None)  # needed for the stale check to be scheduled
    coordinator._handle_frame(parse_frame(LIVE_FRAME))
    assert coordinator.last_update_success

    # 30 s without frames: still fresh enough.
    freezer.tick(timedelta(seconds=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert coordinator.last_update_success

    # 61 s without frames: entities become unavailable.
    freezer.tick(timedelta(seconds=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert not coordinator.last_update_success
    assert "No data from the heat pump via 192.0.2.10:8899" in str(coordinator.last_exception)

    # The next frame brings them back, even with the same values.
    coordinator._handle_frame(parse_frame(LIVE_FRAME))
    assert coordinator.last_update_success


async def test_no_frame_ever_fails_with_listener_error(hass: HomeAssistant) -> None:
    coordinator = _coordinator(hass)
    coordinator.listener.last_error = "Connection refused"
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert "(Connection refused)" in str(coordinator.last_exception)


async def test_async_start_listens_until_entry_ends(
    hass: HomeAssistant, socket_a: FakeSocketA
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "127.0.0.1", CONF_PORT: socket_a.port}
    )
    entry.add_to_hass(hass)
    coordinator = AmitimeCoordinator(hass, entry)
    coordinator.async_start()
    await socket_a.connected.wait()
    await socket_a.send(LIVE_FRAME)
    async with asyncio.timeout(2):
        while coordinator.data.live is None:
            await asyncio.sleep(0.01)
    assert coordinator.listener.connected

    for task in list(entry._background_tasks):  # what unloading the entry does
        task.cancel()
    await hass.async_block_till_done()
    assert not coordinator.listener.connected
    assert socket_a.received == b""
