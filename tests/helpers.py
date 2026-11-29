"""Load the pure modules without Home Assistant, and a fake inverter."""

from __future__ import annotations

import asyncio
import importlib.util
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

PACKAGE = Path(__file__).resolve().parent.parent / "custom_components" / "sunwoda_suness"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"suness_{name}", PACKAGE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


modbus = load("modbus")
registers = load("registers")


class FakeInverter:
    """Answers RTU frames over TCP like the SunESS adapter (FC 03, 04, 10)."""

    def __init__(self, slave: int = 1) -> None:
        self.slave = slave
        self.input: Dict[int, int] = {}
        self.holding: Dict[int, int] = {}
        self.writes: List[tuple] = []
        self.requests: List[tuple] = []
        self.valid: Optional[Set[int]] = None  # input registers that exist; None = all
        self.drop_next = 0  # close the connection instead of answering
        self.garble_next = 0  # answer with a wrong CRC
        self.connections = 0
        self.server: Optional[asyncio.AbstractServer] = None
        self.port = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()

    def set_u32(self, address: int, value: int) -> None:
        self.input[address] = value >> 16
        self.input[address + 1] = value & 0xFFFF

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        crc = modbus.crc16
        try:
            while True:
                head = await reader.readexactly(2)
                unit, function = head
                if function in (3, 4):
                    body = await reader.readexactly(6)
                    address, count = struct.unpack(">HH", body[:4])
                else:
                    pre = await reader.readexactly(5)
                    address, count, size = struct.unpack(">HHB", pre)
                    body = pre + await reader.readexactly(size + 2)
                self.requests.append((function, address, count))
                if self.drop_next:
                    self.drop_next -= 1
                    writer.close()
                    return
                if function == 4 and self.valid is not None and any(
                    a not in self.valid for a in range(address, address + count)
                ):
                    frame = bytes([self.slave, function | 0x80, 2])
                elif function in (3, 4):
                    table = self.input if function == 4 else self.holding
                    words = [table.get(a, 0) for a in range(address, address + count)]
                    frame = bytes([self.slave, function, 2 * count]) + struct.pack(f">{count}H", *words)
                else:
                    values = struct.unpack(f">{count}H", body[5 : 5 + 2 * count])
                    for i, v in enumerate(values):
                        self.holding[address + i] = v
                    self.writes.append((address, list(values)))
                    frame = bytes([self.slave, function]) + struct.pack(">HH", address, count)
                check = crc(frame)
                if self.garble_next:
                    self.garble_next -= 1
                    check = bytes([check[0] ^ 0xFF, check[1]])
                writer.write(frame + check)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()
