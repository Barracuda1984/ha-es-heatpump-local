"""Config flow for Amitime Local.

The user enters the USR-W600's address. The flow connects to Socket A, waits
for the first frame (the panel sends one every 10 s) and uses the module's
MAC address from that frame as the unique ID.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.device_registry import format_mac

from .client import CannotConnect, NoData, async_probe
from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT, DOMAIN, LOGGER, PROBE_TIMEOUT


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
        }
    )


class AmitimeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Amitime Local."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Wi-Fi module's address."""
        return await self._async_step_connection("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address, e.g. after the module got a new IP."""
        return await self._async_step_connection("reconfigure", user_input)

    async def _async_step_connection(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_HOST: user_input[CONF_HOST].strip(), CONF_PORT: user_input[CONF_PORT]}
            try:
                frame = await async_probe(data[CONF_HOST], data[CONF_PORT], PROBE_TIMEOUT)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except NoData:
                errors["base"] = "no_data"
            except Exception:  # noqa: BLE001
                LOGGER.exception("Unexpected error while probing the heat pump")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(format_mac(frame.mac))
                if step_id == "reconfigure":
                    self._abort_if_unique_id_mismatch(reason="wrong_device")
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data=data
                    )
                self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(title="Heat pump", data=data)

        defaults = user_input or (
            dict(self._get_reconfigure_entry().data) if step_id == "reconfigure" else {}
        )
        return self.async_show_form(step_id=step_id, data_schema=_schema(defaults), errors=errors)
