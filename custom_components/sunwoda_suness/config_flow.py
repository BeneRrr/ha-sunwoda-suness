"""Config flow for the SunESS Power."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback

from . import yaml_package_active
from .const import (
    CONF_EMS_CONTROL,
    CONF_SLAVE,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .modbus import ModbusError, RtuOverTcpClient
from .registers import REGISTERS, decode

_LOGGER = logging.getLogger(__name__)

SERIAL = next(r for r in REGISTERS if r.key == "serial_number")

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Required(CONF_SLAVE, default=DEFAULT_SLAVE): vol.All(vol.Coerce(int), vol.Range(min=1, max=247)),
    }
)


async def _read_serial(data: Dict[str, Any]) -> str:
    """Connect once and read the serial number; raises ModbusError."""
    client = RtuOverTcpClient(data[CONF_HOST], data[CONF_PORT], data[CONF_SLAVE])
    try:
        words = await client.read_input_registers(SERIAL.address, SERIAL.count)
    finally:
        await client.close()
    serial = decode(SERIAL, words)
    return str(serial) if serial else f"{data[CONF_HOST]}-{data[CONF_SLAVE]}"


class SunessConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: Optional[Dict[str, Any]] = None) -> ConfigFlowResult:
        errors: Dict[str, str] = {}
        if user_input is not None:
            user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
            if yaml_package_active(self.hass):
                errors["base"] = "yaml_active"
            else:
                serial = await self._probe(user_input, errors)
                if serial is not None:
                    await self.async_set_unique_id(serial)
                    self._abort_if_unique_id_configured(updates=user_input)
                    return self.async_create_entry(title=DEFAULT_NAME, data=user_input)
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input), errors=errors
        )

    async def async_step_reconfigure(self, user_input: Optional[Dict[str, Any]] = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: Dict[str, str] = {}
        if user_input is not None:
            user_input = {**user_input, CONF_HOST: user_input[CONF_HOST].strip()}
            # The adapter takes only one connection: let go of ours for the test
            if entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY):
                await self.hass.config_entries.async_unload(entry.entry_id)
            serial = await self._probe(user_input, errors)
            if serial is not None:
                if serial == entry.unique_id:
                    return self.async_update_reload_and_abort(entry, data_updates=user_input)
                errors["base"] = "wrong_device"
            # Nothing changed: reconnect with the previous settings
            if entry.state is ConfigEntryState.NOT_LOADED:
                await self.hass.config_entries.async_setup(entry.entry_id)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or dict(entry.data)),
            errors=errors,
        )

    async def _probe(self, data: Dict[str, Any], errors: Dict[str, str]) -> Optional[str]:
        try:
            return await _read_serial(data)
        except ModbusError as err:
            _LOGGER.debug("Connection test failed: %s", err)
            errors["base"] = "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error during the connection test")
            errors["base"] = "unknown"
        return None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SunessOptionsFlow:
        return SunessOptionsFlow()


class SunessOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: Optional[Dict[str, Any]] = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL, default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
                vol.Required(CONF_EMS_CONTROL, default=options.get(CONF_EMS_CONTROL, False)): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
