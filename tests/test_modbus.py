"""Tests for the RTU over TCP client against a fake inverter."""

from __future__ import annotations

import asyncio
import unittest

from helpers import FakeInverter, modbus


def run(coro):
    return asyncio.run(coro)


async def _with_inverter(test, **client_args):
    inverter = FakeInverter()
    await inverter.start()
    client = modbus.RtuOverTcpClient("127.0.0.1", inverter.port, pause=0, connect_delay=0, timeout=1, **client_args)
    try:
        await test(inverter, client)
    finally:
        await client.close()
        await inverter.stop()


class CrcTest(unittest.TestCase):
    def test_known_frame(self):
        # Textbook example: read holding register 0, unit 1 -> CRC 84 0A
        self.assertEqual(modbus.crc16(bytes.fromhex("010300000001")), bytes.fromhex("840A"))


class ClientTest(unittest.TestCase):
    def test_reads_input_and_holding(self):
        async def test(inverter, client):
            inverter.input.update({351: 0xFF38, 352: 7})
            inverter.holding[937] = 5000
            self.assertEqual(await client.read_input_registers(351, 2), [0xFF38, 7])
            self.assertEqual(await client.read_holding_registers(937, 1), [5000])
            self.assertEqual(inverter.connections, 1)  # one connection is kept open

        run(_with_inverter(test))

    def test_writes_with_function_10(self):
        async def test(inverter, client):
            await client.write_registers(940, [-1500 & 0xFFFF])
            self.assertEqual(inverter.writes, [(940, [0xFA24])])
            self.assertEqual(inverter.requests[-1][0], 0x10)

        run(_with_inverter(test))

    def test_device_exception(self):
        async def test(inverter, client):
            inverter.valid = {1, 2}
            with self.assertRaises(modbus.ModbusDeviceError) as ctx:
                await client.read_input_registers(45, 4)
            self.assertEqual(ctx.exception.code, 2)
            # the connection stays usable
            self.assertEqual(await client.read_input_registers(1, 2), [0, 0])
            self.assertEqual(inverter.connections, 1)

        run(_with_inverter(test))

    def test_reconnects_after_dropped_connection(self):
        async def test(inverter, client):
            inverter.input[3] = 2
            await client.read_input_registers(3, 1)
            inverter.drop_next = 1
            self.assertEqual(await client.read_input_registers(3, 1), [2])
            self.assertEqual(inverter.connections, 2)

        run(_with_inverter(test))

    def test_retries_once_after_crc_error(self):
        async def test(inverter, client):
            inverter.input[3] = 4
            inverter.garble_next = 1
            self.assertEqual(await client.read_input_registers(3, 1), [4])

        run(_with_inverter(test))

    def test_gives_up_after_second_failure(self):
        async def test(inverter, client):
            inverter.garble_next = 2
            with self.assertRaises(modbus.ModbusConnectionError):
                await client.read_input_registers(3, 1)

        run(_with_inverter(test))

    def test_no_server(self):
        async def test():
            client = modbus.RtuOverTcpClient("127.0.0.1", 9, timeout=1, connect_delay=0)
            with self.assertRaises(modbus.ModbusConnectionError):
                await client.read_input_registers(3, 1)

        run(test())

    def test_answer_from_other_unit_is_rejected(self):
        async def test(inverter, client):
            inverter.slave = 5
            with self.assertRaises(modbus.ModbusConnectionError):
                await client.read_input_registers(3, 1)

        run(_with_inverter(test))


if __name__ == "__main__":
    unittest.main()
