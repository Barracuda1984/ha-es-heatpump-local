"""Tests for the config flow."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.amitime_local.client import CannotConnect, NoData
from custom_components.amitime_local.const import CONF_HOST, CONF_PORT, DOMAIN
from custom_components.amitime_local.protocol import parse_frame

from .frames import IDENTITY, LIVE_FRAME, LIVE_VALUES, MAC, build_frame

INPUT = {CONF_HOST: " 192.0.2.10 ", CONF_PORT: 8899}
DATA = {CONF_HOST: "192.0.2.10", CONF_PORT: 8899}


@pytest.fixture
def probe() -> Generator[AsyncMock]:
    with (
        patch(
            "custom_components.amitime_local.config_flow.async_probe",
            return_value=parse_frame(LIVE_FRAME),
        ) as mock,
        patch("custom_components.amitime_local.async_setup_entry", return_value=True),
    ):
        yield mock


async def test_user_creates_entry(hass: HomeAssistant, probe: AsyncMock) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    assert result["result"].unique_id == MAC
    probe.assert_awaited_once_with("192.0.2.10", 8899, 30.0)


@pytest.mark.parametrize(
    ("error", "key"),
    [(CannotConnect("refused"), "cannot_connect"), (NoData("silent"), "no_data"), (RuntimeError, "unknown")],
)
async def test_user_errors_then_recover(
    hass: HomeAssistant, probe: AsyncMock, error: Exception, key: str
) -> None:
    probe.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}

    probe.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_already_configured_updates_address(
    hass: HomeAssistant, probe: AsyncMock
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "old", CONF_PORT: 1})
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == DATA


async def test_reconfigure(hass: HomeAssistant, probe: AsyncMock) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "old", CONF_PORT: 8899})
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    assert result["data_schema"]({})[CONF_HOST] == "old"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == DATA


async def test_reconfigure_other_heat_pump(hass: HomeAssistant, probe: AsyncMock) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "old", CONF_PORT: 8899})
    entry.add_to_hass(hass)
    other = IDENTITY[:6] + b"\x99" + IDENTITY[7:]
    probe.return_value = parse_frame(build_frame(1, LIVE_VALUES, other))
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data[CONF_HOST] == "old"
