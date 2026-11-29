"""Battery setpoint (only with the EMS option)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import SunessCoordinator
from .entity import SunessEntity
from .modbus import ModbusError
from .registers import SETPOINT_LIMIT

SETPOINT = NumberEntityDescription(
    key="battery_setpoint",
    translation_key="battery_setpoint",
    native_min_value=-SETPOINT_LIMIT,
    native_max_value=SETPOINT_LIMIT,
    native_step=100,
    native_unit_of_measurement=UnitOfPower.WATT,
    device_class=NumberDeviceClass.POWER,
    mode=NumberMode.BOX,
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: SunessCoordinator = entry.runtime_data
    async_add_entities([SunessSetpoint(coordinator)])


class SunessSetpoint(SunessEntity, RestoreNumber):
    """Positive = charge, negative = discharge. Sent only while battery control is on."""

    _suness_domain = "number"

    def __init__(self, coordinator: SunessCoordinator) -> None:
        super().__init__(coordinator, SETPOINT, "suness_batterie_sollwert")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.coordinator.ems_setpoint = int(last.native_value)

    @property
    def native_value(self) -> Optional[float]:
        return self.coordinator.ems_setpoint

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        # What is actually sent after the inverter's limits (937/938)
        return {"effective_setpoint": self.coordinator.ems_effective_setpoint()}

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_set_ems_setpoint(value)
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="write_failed", translation_placeholders={"error": str(err)}
            ) from err
