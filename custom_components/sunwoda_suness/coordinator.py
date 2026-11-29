"""Polling and battery control for the SunESS Power."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_EMS_CONTROL,
    DEFAULT_MODEL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EMS_KEEPALIVE_SECONDS,
    MANUFACTURER,
)
from .modbus import ModbusConnectionError, ModbusDeviceError, ModbusError, RtuOverTcpClient
from .registers import (
    FAST,
    GROUP_SECONDS,
    HOLDING,
    REG_BATTERY_SETPOINT,
    REG_STORAGE_MODE,
    REG_WORK_MODE,
    Block,
    clamp_setpoint,
    decode_block,
    plan_blocks,
    registers_for,
    split_block,
    to_register,
)

_LOGGER = logging.getLogger(__name__)

ILLEGAL_ADDRESS = 2


class SunessCoordinator(DataUpdateCoordinator[Dict[str, Any]]):
    """Reads all registers in groups with their own intervals."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: RtuOverTcpClient) -> None:
        scan = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.host}",
            update_interval=timedelta(seconds=scan),
        )
        self.client = client
        self.serial = entry.unique_id or entry.entry_id
        self.ems_enabled = bool(entry.options.get(CONF_EMS_CONTROL, False))
        registers = registers_for(self.ems_enabled)
        self._registers = {r.key: r for r in registers}
        self._blocks: List[Block] = plan_blocks(registers)
        self._group_seconds = {FAST: scan, **GROUP_SECONDS}
        self._last_read: Dict[str, float] = {}

        # Battery control (only with the EMS option)
        self.ems_active = False
        self.ems_setpoint = 0
        self._ems_prepared = False
        self._ems_last_write: Optional[float] = None

    @property
    def device_info(self) -> DeviceInfo:
        data = self.data or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial)},
            manufacturer=MANUFACTURER,
            model=data.get("model") or DEFAULT_MODEL,
            name=self.config_entry.title,
            serial_number=data.get("serial_number"),
        )

    async def _async_update_data(self) -> Dict[str, Any]:
        now = time.monotonic()
        due = {
            group
            for group, seconds in self._group_seconds.items()
            if group not in self._last_read or now - self._last_read[group] >= seconds - 1
        }
        data = dict(self.data or {})
        try:
            for block in [b for b in self._blocks if b.group in due]:
                await self._read_block(block, data)
        except ModbusConnectionError as err:
            self._ems_prepared = False  # the inverter may have restarted
            raise UpdateFailed(f"Error communicating with the inverter: {err}") from err
        for group in due:
            self._last_read[group] = now

        if self.ems_active:
            try:
                await self._ems_send(data)
            except ModbusError as err:
                _LOGGER.warning("Could not send the battery setpoint: %s", err)
        return data

    async def _read_block(self, block: Block, data: Dict[str, Any]) -> None:
        read = (
            self.client.read_holding_registers if block.table == HOLDING else self.client.read_input_registers
        )
        try:
            words = await read(block.address, block.count)
        except ModbusDeviceError as err:
            if len(block.registers) > 1:
                # The device rejects the combined range: read these one by one from now on
                _LOGGER.debug("Splitting registers %s-%s: %s", block.address, block.address + block.count - 1, err)
                singles = split_block(block)
                index = self._blocks.index(block)
                self._blocks[index : index + 1] = singles
                for single in singles:
                    await self._read_block(single, data)
                return
            if err.code == ILLEGAL_ADDRESS:
                _LOGGER.info("Register %s is not supported by this inverter, skipping it", block.address)
                self._blocks.remove(block)
            else:
                _LOGGER.debug("Reading register %s failed: %s", block.address, err)
            for reg in block.registers:
                data.setdefault(reg.key, None)
            return

        for key, value in decode_block(block, words).items():
            reg = self._registers[key]
            old = data.get(key)
            if reg.total and old is not None and (value is None or value < old):
                # Lifetime counters never go down; a lower value is a read glitch
                _LOGGER.debug("Ignoring %s = %s (was %s)", key, value, old)
                continue
            data[key] = value

    # -- battery control ----------------------------------------------------

    async def async_set_ems_active(self, active: bool) -> None:
        self.ems_active = active
        if active:
            self._ems_prepared = False
            try:
                await self._ems_send(self.data or {}, force=True)
            except ModbusError:
                self.ems_active = False
                raise
            finally:
                self.async_update_listeners()
            return
        else:
            # The inverter returns to its own mode within 5 minutes once 940 is no longer written
            self.ems_setpoint = 0
            self._ems_last_write = None
        self.async_update_listeners()

    async def async_set_ems_setpoint(self, watts: float) -> None:
        self.ems_setpoint = int(round(watts))
        if self.ems_active:
            await self._ems_send(self.data or {}, force=True)
        self.async_update_listeners()

    def ems_effective_setpoint(self, data: Optional[Dict[str, Any]] = None) -> int:
        data = data if data is not None else (self.data or {})
        return clamp_setpoint(
            self.ems_setpoint, data.get("ems_max_charge_power"), data.get("ems_max_discharge_power")
        )

    async def _ems_send(self, data: Dict[str, Any], force: bool = False) -> None:
        now = time.monotonic()
        if not force and self._ems_last_write is not None and now - self._ems_last_write < EMS_KEEPALIVE_SECONDS:
            return
        if not self._ems_prepared:
            # Energy storage mode with load priority, once per session (kept in the inverter's RAM)
            await self.client.write_registers(REG_WORK_MODE, [1])
            await asyncio.sleep(1)
            await self.client.write_registers(REG_STORAGE_MODE, [2])
            await asyncio.sleep(1)
            self._ems_prepared = True
        await self.client.write_registers(REG_BATTERY_SETPOINT, [to_register(self.ems_effective_setpoint(data))])
        self._ems_last_write = now
