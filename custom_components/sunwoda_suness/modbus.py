"""Minimal Modbus RTU over TCP client for the SunESS Power.

The inverter's network adapter forwards raw RTU frames (with CRC, no MBAP header)
on port 9371 and accepts only one connection at a time. It supports function codes
03 (read holding), 04 (read input) and 10 (write multiple), but not 06.

No Home Assistant imports, so it can be tested on its own.
"""

from __future__ import annotations

import asyncio
import struct
import time
from typing import List, Optional, Sequence

READ_HOLDING = 0x03
READ_INPUT = 0x04
WRITE_MULTIPLE = 0x10


def crc16(data: bytes) -> bytes:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


class ModbusError(Exception):
    """Base class for communication problems."""


class ModbusConnectionError(ModbusError):
    """No connection, timeout or a garbled answer."""


class ModbusDeviceError(ModbusError):
    """The device answered with a Modbus exception (e.g. 2 = illegal address)."""

    def __init__(self, function: int, address: int, code: int) -> None:
        super().__init__(f"Modbus exception {code} for function {function:02X}h at register {address}")
        self.code = code


class RtuOverTcpClient:
    """Keeps one connection open and serialises all requests."""

    def __init__(
        self,
        host: str,
        port: int,
        slave: int = 1,
        timeout: float = 5.0,
        pause: float = 0.1,
        connect_delay: float = 1.0,
    ) -> None:
        self.host = host
        self.port = port
        self.slave = slave
        self.timeout = timeout
        self.pause = pause  # the adapter needs short breaks between frames
        self.connect_delay = connect_delay
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._lock = asyncio.Lock()
        self._last = 0.0

    @property
    def connected(self) -> bool:
        return self._writer is not None

    async def close(self) -> None:
        async with self._lock:
            await self._close()

    async def read_input_registers(self, address: int, count: int) -> List[int]:
        return await self._request(READ_INPUT, address, struct.pack(">HH", address, count), count)

    async def read_holding_registers(self, address: int, count: int) -> List[int]:
        return await self._request(READ_HOLDING, address, struct.pack(">HH", address, count), count)

    async def write_registers(self, address: int, values: Sequence[int]) -> None:
        words = [int(v) & 0xFFFF for v in values]
        payload = struct.pack(f">HHB{len(words)}H", address, len(words), 2 * len(words), *words)
        await self._request(WRITE_MULTIPLE, address, payload, None)

    # -- internals ---------------------------------------------------------

    async def _close(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 2)
            except (OSError, asyncio.TimeoutError):
                pass

    async def _connect(self) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout
            )
        except (OSError, asyncio.TimeoutError) as err:
            raise ModbusConnectionError(f"Cannot connect to {self.host}:{self.port}: {err or 'timeout'}") from err
        await asyncio.sleep(self.connect_delay)

    async def _request(self, function: int, address: int, payload: bytes, words: Optional[int]) -> List[int]:
        async with self._lock:
            for attempt in (1, 2):
                try:
                    if self._writer is None:
                        await self._connect()
                    wait = self.pause - (time.monotonic() - self._last)
                    if wait > 0:
                        await asyncio.sleep(wait)
                    return await asyncio.wait_for(self._exchange(function, address, payload, words), self.timeout)
                except ModbusDeviceError:
                    raise
                except (OSError, EOFError, asyncio.TimeoutError, ModbusConnectionError) as err:
                    # Unknown state of the stream: start over with a fresh connection
                    await self._close()
                    if attempt == 2:
                        if isinstance(err, ModbusConnectionError):
                            raise
                        raise ModbusConnectionError(f"{type(err).__name__}: {err}") from err
                finally:
                    self._last = time.monotonic()
        raise AssertionError("unreachable")

    async def _exchange(self, function: int, address: int, payload: bytes, words: Optional[int]) -> List[int]:
        assert self._reader is not None and self._writer is not None
        frame = bytes([self.slave, function]) + payload
        self._writer.write(frame + crc16(frame))
        await self._writer.drain()

        reader = self._reader
        head = await reader.readexactly(2)
        if head[0] != self.slave:
            raise ModbusConnectionError(f"Answer from unit {head[0]}, expected {self.slave}")
        if head[1] == function | 0x80:
            rest = await reader.readexactly(3)
            self._check(head + rest[:1], rest[1:])
            raise ModbusDeviceError(function, address, rest[0])
        if head[1] != function:
            raise ModbusConnectionError(f"Answer with function {head[1]:02X}h, expected {function:02X}h")

        if function == WRITE_MULTIPLE:
            rest = await reader.readexactly(6)
            self._check(head + rest[:4], rest[4:])
            return []

        size = (await reader.readexactly(1))[0]
        body = await reader.readexactly(size + 2)
        self._check(head + bytes([size]) + body[:size], body[size:])
        if words is not None and size != 2 * words:
            raise ModbusConnectionError(f"Got {size} bytes, expected {2 * words}")
        return list(struct.unpack(f">{size // 2}H", body[:size]))

    @staticmethod
    def _check(data: bytes, crc: bytes) -> None:
        if crc16(data) != crc:
            raise ModbusConnectionError("CRC mismatch")
