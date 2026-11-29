"""Sunwoda SunESS Power hybrid inverter via Modbus RTU over TCP."""

from __future__ import annotations

import logging
from typing import List

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import CONF_SLAVE, DOMAIN, LEGACY_OBSOLETE_UNIQUE_IDS, LEGACY_PLATFORMS
from .coordinator import SunessCoordinator
from .modbus import RtuOverTcpClient

_LOGGER = logging.getLogger(__name__)


def _platforms(coordinator: SunessCoordinator) -> List[Platform]:
    if coordinator.ems_enabled:
        return [Platform.SENSOR, Platform.SWITCH, Platform.NUMBER]
    return [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = RtuOverTcpClient(entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_SLAVE])
    coordinator = SunessCoordinator(hass, entry, client)

    _take_over_legacy_entities(hass)
    _remove_disabled_ems_entities(hass, entry, coordinator)

    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.close()
        raise

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(coordinator))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator: SunessCoordinator = entry.runtime_data
    unloaded = await hass.config_entries.async_unload_platforms(entry, _platforms(coordinator))
    if unloaded:
        await coordinator.client.close()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def legacy_unique_ids() -> List[str]:
    from .sensor import SENSORS

    return [d.legacy_unique_id for d in SENSORS if d.legacy_unique_id] + list(LEGACY_OBSOLETE_UNIQUE_IDS)


@callback
def yaml_package_active(hass: HomeAssistant) -> bool:
    """True while entities of the YAML package are still loaded."""
    registry = er.async_get(hass)
    for unique_id in legacy_unique_ids():
        for platform in LEGACY_PLATFORMS:
            entity_id = registry.async_get_entity_id("sensor", platform, unique_id)
            state = hass.states.get(entity_id) if entity_id else None
            if state is not None and not state.attributes.get("restored"):
                return True
    return False


@callback
def _take_over_legacy_entities(hass: HomeAssistant) -> None:
    """Remove leftover entities of the YAML package so ours get their entity IDs.

    Recorded statistics belong to the entity ID, so they continue seamlessly.
    Only entities that no longer exist are removed (no state, or a restored one).
    """
    registry = er.async_get(hass)
    for unique_id in legacy_unique_ids():
        for platform in LEGACY_PLATFORMS:
            entity_id = registry.async_get_entity_id("sensor", platform, unique_id)
            if entity_id is None:
                continue
            state = hass.states.get(entity_id)
            if state is not None and not state.attributes.get("restored"):
                _LOGGER.warning(
                    "%s from the YAML package is still active. Remove the package to let this integration take over",
                    entity_id,
                )
                continue
            _LOGGER.info("Taking over %s from the YAML package", entity_id)
            registry.async_remove(entity_id)


@callback
def _remove_disabled_ems_entities(hass: HomeAssistant, entry: ConfigEntry, coordinator: SunessCoordinator) -> None:
    """Without battery control, its entities disappear instead of staying unavailable."""
    if coordinator.ems_enabled:
        return
    from .sensor import SENSORS

    keys = [d.key for d in SENSORS if d.ems] + ["ems_control", "battery_setpoint"]
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if any(entity.unique_id == f"{coordinator.serial}_{key}" for key in keys):
            registry.async_remove(entity.entity_id)
