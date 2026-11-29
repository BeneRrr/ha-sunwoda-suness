"""Battery control switch (only with the EMS option)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .coordinator import SunessCoordinator
from .entity import SunessEntity
from .modbus import ModbusError

EMS_SWITCH = SwitchEntityDescription(key="ems_control", translation_key="ems_control")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: SunessCoordinator = entry.runtime_data
    async_add_entities([SunessEmsSwitch(coordinator)])


class SunessEmsSwitch(SunessEntity, SwitchEntity, RestoreEntity):
    """While on, the battery setpoint is written every minute."""

    _suness_domain = "switch"

    def __init__(self, coordinator: SunessCoordinator) -> None:
        super().__init__(coordinator, EMS_SWITCH, "suness_ems_steuerung")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state == STATE_ON:
            # Resume after a restart; the next poll prepares the inverter and sends the setpoint
            self.coordinator.ems_active = True

    @property
    def is_on(self) -> bool:
        return self.coordinator.ems_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        try:
            await self.coordinator.async_set_ems_active(True)
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="write_failed", translation_placeholders={"error": str(err)}
            ) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_ems_active(False)
