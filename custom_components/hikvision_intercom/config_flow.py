"""Config flow for Hikvision Intercom (2-Wire)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from aiohikvision import (
    BadCredentials,
    HikvisionClient,
    HikvisionError,
    LockedOut,
    Unreachable,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_DOOR_COUNT,
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_RTSP_PORT,
    CONF_SDK_PORT,
    CONF_USERNAME,
    DEFAULT_DOOR_COUNT,
    DEFAULT_NAME,
    DEFAULT_RTSP_PORT,
    DEFAULT_SDK_PORT,
    DEFAULT_USERNAME,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class HikvisionIntercomConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Hikvision Intercom."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()

            if error := await self._test_login(user_input):
                errors["base"] = error

            if not errors:
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME) or DEFAULT_NAME,
                    data=user_input,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default="192.168.0.38"): str,
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_SDK_PORT, default=DEFAULT_SDK_PORT): vol.Coerce(int),
                vol.Required(CONF_RTSP_PORT, default=DEFAULT_RTSP_PORT): vol.Coerce(int),
                vol.Required(
                    CONF_DOOR_COUNT, default=DEFAULT_DOOR_COUNT
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    async def _test_login(self, user_input: dict[str, Any]) -> str | None:
        """Log in to the door station once; return the error to show, if any."""
        client = HikvisionClient(async_get_clientsession(self.hass))
        try:
            await client.connect(
                user_input[CONF_HOST],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                port=user_input[CONF_SDK_PORT],
                sdk=True,
            )
        except BadCredentials:
            return "invalid_auth"
        except LockedOut:
            return "locked_out"
        except Unreachable:
            return "cannot_connect_device"
        except HikvisionError as err:
            _LOGGER.warning("The door station refused the connection: %s", err)
            return "refused"
        finally:
            await client.close()
        return None
