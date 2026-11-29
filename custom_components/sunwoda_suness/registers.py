"""Register map of the Sunwoda SunESS Power hybrid inverter.

Source: Sunwoda Modbus Protocol Hybrid Inverter V1.14 (2026-08-05).
Addresses are decimal and start at 0. 32-bit values have the high word first.

This module has no Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple, Union

INPUT = "input"  # function code 04, read-only registers
HOLDING = "holding"  # function code 03 (read) / 10 (write)

U16 = "u16"
S16 = "s16"
U32 = "u32"
STR = "str"

# Poll groups. FAST follows the configured scan interval, the others are fixed.
FAST = "fast"
MEDIUM = "medium"
SLOW = "slow"
STATIC = "static"
GROUP_SECONDS = {MEDIUM: 30, SLOW: 60, STATIC: 3600}

# Holding registers for external EMS control (protocol chapters 9 and 10)
REG_WORK_MODE = 930  # 1 = energy storage mode
REG_STORAGE_MODE = 931  # 2 = load priority
REG_BATTERY_SETPOINT = 940  # W, + charge / - discharge, rewrite at least every 5 min
SETPOINT_LIMIT = 16500

Value = Union[int, float, str, None]


@dataclass(frozen=True)
class Register:
    """One value in the register map."""

    key: str
    address: int
    dtype: str
    group: str
    scale: float = 1.0
    length: int = 0  # number of registers for strings
    table: str = INPUT
    total: bool = False  # lifetime counter that never decreases

    @property
    def count(self) -> int:
        if self.dtype == STR:
            return self.length
        return 2 if self.dtype == U32 else 1

    @property
    def end(self) -> int:
        return self.address + self.count


def _energy(key: str, address: int, total: bool) -> Register:
    return Register(key, address, U32, SLOW, scale=0.1, total=total)


REGISTERS: Tuple[Register, ...] = (
    # Device information
    Register("serial_number", 70, STR, STATIC, length=8),
    Register("rated_power", 83, U16, STATIC),
    Register("model", 108, STR, STATIC, length=15),
    Register("battery_soh", 612, U16, STATIC),
    # Status
    Register("priority_code", 2, U16, MEDIUM),
    Register("status_code", 3, U16, MEDIUM),
    Register("mode_code", 4, U16, MEDIUM),
    Register("ems_alarm", 5, U16, MEDIUM),
    Register("ems_fault", 9, U16, SLOW),
    # Power
    Register("inverter_power", 330, S16, FAST),
    Register("grid_power", 351, S16, FAST),  # negative = import
    Register("backup_load_power", 372, S16, FAST),
    Register("pv1_power", 387, U16, FAST),
    Register("pv2_power", 390, U16, FAST),
    Register("home_load_power", 408, S16, FAST),
    Register("battery_power", 420, S16, FAST),  # positive = charging
    Register("grid_power_l1", 342, S16, MEDIUM),  # positive = import (reverse of 351)
    Register("grid_power_l2", 343, S16, MEDIUM),
    Register("grid_power_l3", 344, S16, MEDIUM),
    # Battery
    Register("battery_soc", 422, U16, MEDIUM),
    Register("battery_voltage", 429, U16, MEDIUM, scale=0.1),
    Register("battery_current", 430, S16, MEDIUM, scale=0.1),
    Register("inverter_temperature", 407, S16, SLOW, scale=0.1),
    Register("cell_temperature", 625, S16, SLOW, scale=0.1),
    # Grid
    Register("grid_voltage_l1", 333, U16, SLOW, scale=0.1),
    Register("grid_voltage_l2", 334, U16, SLOW, scale=0.1),
    Register("grid_voltage_l3", 335, U16, SLOW, scale=0.1),
    Register("grid_frequency", 336, U16, SLOW, scale=0.01),
    # Energy, 0.1 kWh
    _energy("pv1_energy_today", 13, False),
    _energy("pv1_energy_total", 15, True),
    _energy("pv2_energy_today", 17, False),
    _energy("pv2_energy_total", 19, True),
    _energy("pv_energy_today", 25, False),
    _energy("pv_energy_total", 27, True),
    _energy("backup_energy_today", 29, False),
    _energy("backup_energy_total", 31, True),
    _energy("export_energy_today", 33, False),
    _energy("export_energy_total", 35, True),
    _energy("import_energy_today", 37, False),
    _energy("import_energy_total", 39, True),
    _energy("home_energy_today", 41, False),
    _energy("home_energy_total", 43, True),
    _energy("battery_charge_today", 49, False),
    _energy("battery_charge_total", 51, True),
    _energy("battery_discharge_today", 53, False),
    _energy("battery_discharge_total", 55, True),
)

# Read only with battery control enabled: any access to 930-940 makes the
# inverter treat the reader as its energy manager.
EMS_REGISTERS: Tuple[Register, ...] = (
    Register("ems_max_charge_power", 937, U16, MEDIUM, table=HOLDING),
    Register("ems_max_discharge_power", 938, U16, MEDIUM, table=HOLDING),
    Register("ems_battery_power", 939, S16, MEDIUM, table=HOLDING),
)


def registers_for(ems: bool) -> Tuple[Register, ...]:
    return REGISTERS + EMS_REGISTERS if ems else REGISTERS


def decode(reg: Register, words: Sequence[int]) -> Value:
    """Turn raw register words into a value; None for the device's 'invalid' markers."""
    if reg.dtype == STR:
        raw = b"".join(w.to_bytes(2, "big") for w in words)
        text = raw.replace(b"\xff", b"").split(b"\x00")[0].decode("ascii", "ignore").strip()
        return text or None
    if reg.dtype == U32:
        raw = (words[0] << 16) | words[1]
        if raw == 0xFFFFFFFF:
            return None
    elif reg.dtype == S16:
        raw = words[0]
        if raw == 0x7FFF:
            return None
        if raw >= 0x8000:
            raw -= 0x10000
    else:
        raw = words[0]
        if raw == 0xFFFF:
            return None
    if reg.scale == 1:
        return raw
    digits = max(0, len(repr(reg.scale).split(".")[-1]))
    return round(raw * reg.scale, digits)


@dataclass(frozen=True)
class Block:
    """Registers fetched with a single request."""

    table: str
    group: str
    address: int
    count: int
    registers: Tuple[Register, ...]


def plan_blocks(registers: Sequence[Register], max_gap: int = 2, max_count: int = 40) -> List[Block]:
    """Merge registers of the same table and group into as few requests as possible."""
    blocks: List[Block] = []
    current: List[Register] = []

    def close() -> None:
        if current:
            start = current[0].address
            end = max(r.end for r in current)
            blocks.append(Block(current[0].table, current[0].group, start, end - start, tuple(current)))

    for reg in sorted(registers, key=lambda r: (r.table, r.group, r.address)):
        if current:
            head = current[0]
            end = max(r.end for r in current)
            same = head.table == reg.table and head.group == reg.group
            if same and reg.address - end <= max_gap and reg.end - head.address <= max_count:
                current.append(reg)
                continue
            close()
        current = [reg]
    close()
    return blocks


def split_block(block: Block) -> List[Block]:
    """One block per register, for devices that reject a combined range."""
    return [Block(block.table, block.group, r.address, r.count, (r,)) for r in block.registers]


def decode_block(block: Block, words: Sequence[int]) -> Dict[str, Value]:
    values: Dict[str, Value] = {}
    for reg in block.registers:
        offset = reg.address - block.address
        values[reg.key] = decode(reg, words[offset : offset + reg.count])
    return values


def to_register(value: int) -> int:
    """Signed 16-bit value as register word (two's complement)."""
    return int(value) & 0xFFFF


def clamp_setpoint(setpoint: float, max_charge: Optional[float], max_discharge: Optional[float]) -> int:
    """Battery setpoint within the limits the inverter reports (937/938) and the protocol range."""
    value = int(round(setpoint))
    if value > 0 and max_charge is not None:
        value = min(value, int(max_charge))
    if value < 0 and max_discharge is not None:
        value = max(value, -int(max_discharge))
    return max(-SETPOINT_LIMIT, min(SETPOINT_LIMIT, value))
