"""Diagnostics for the SunESS Power."""

from __future__ import annotations

from typing import Any, Dict

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import SunessCoordinator

REDACT = {CONF_HOST, "serial_number", "unique_id", "title"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> Dict[str, Any]:
    coordinator: SunessCoordinator = entry.runtime_data
    return {
        "entry": async_redact_data(entry.as_dict(), REDACT),
        "data": async_redact_data(coordinator.data or {}, REDACT),
        "ems": {
            "enabled": coordinator.ems_enabled,
            "active": coordinator.ems_active,
            "setpoint": coordinator.ems_setpoint,
            "effective_setpoint": coordinator.ems_effective_setpoint(),
        },
    }
