"""Config flow for the Viomi kettle."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import CONF_PRODUCT_ID, CONF_TOKEN, DEFAULT_PRODUCT_ID, DOMAIN

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")


class ViomiKettleConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            token = user_input[CONF_TOKEN].strip().lower()
            if not MAC_RE.match(address):
                errors[CONF_ADDRESS] = "invalid_address"
            elif not re.fullmatch(r"[0-9a-f]{24}", token):
                errors[CONF_TOKEN] = "invalid_token"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Kettle {address}",
                    data={
                        CONF_ADDRESS: address,
                        CONF_TOKEN: token,
                        CONF_PRODUCT_ID: user_input[CONF_PRODUCT_ID],
                    },
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): str,
                vol.Required(CONF_TOKEN): str,
                vol.Required(CONF_PRODUCT_ID, default=DEFAULT_PRODUCT_ID): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
