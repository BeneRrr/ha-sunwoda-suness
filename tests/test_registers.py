"""Tests for decoding and request planning."""

from __future__ import annotations

import unittest

from helpers import registers as r


def reg(key):
    return next(x for x in r.REGISTERS + r.EMS_REGISTERS if x.key == key)


class DecodeTest(unittest.TestCase):
    def test_signed_grid_power(self):
        self.assertEqual(r.decode(reg("grid_power"), [0xFF38]), -200)
        self.assertEqual(r.decode(reg("grid_power"), [1500]), 1500)

    def test_u32_energy_high_word_first(self):
        # 0x0001_86A0 = 100000 -> 10000.0 kWh
        self.assertEqual(r.decode(reg("pv_energy_total"), [0x0001, 0x86A0]), 10000.0)
        self.assertEqual(r.decode(reg("pv_energy_total"), [0, 123]), 12.3)

    def test_scales(self):
        self.assertEqual(r.decode(reg("grid_frequency"), [5003]), 50.03)
        self.assertEqual(r.decode(reg("battery_current"), [0xFFF6]), -1.0)
        self.assertEqual(r.decode(reg("battery_voltage"), [5123]), 512.3)

    def test_invalid_markers(self):
        self.assertIsNone(r.decode(reg("pv1_power"), [0xFFFF]))
        self.assertIsNone(r.decode(reg("grid_power"), [0x7FFF]))
        self.assertIsNone(r.decode(reg("pv_energy_total"), [0xFFFF, 0xFFFF]))

    def test_string(self):
        words = [int.from_bytes(b"SW", "big"), int.from_bytes(b"12", "big"), 0x3300, 0, 0, 0, 0, 0]
        self.assertEqual(r.decode(reg("serial_number"), words), "SW123")
        self.assertIsNone(r.decode(reg("serial_number"), [0] * 8))


class PlanTest(unittest.TestCase):
    def test_blocks_cover_every_register_once(self):
        blocks = r.plan_blocks(r.registers_for(True))
        keys = [x.key for b in blocks for x in b.registers]
        self.assertEqual(sorted(keys), sorted(x.key for x in r.registers_for(True)))
        for block in blocks:
            for x in block.registers:
                self.assertEqual(x.table, block.table)
                self.assertEqual(x.group, block.group)
                self.assertGreaterEqual(x.address, block.address)
                self.assertLessEqual(x.end, block.address + block.count)

    def test_energy_counters_are_three_requests(self):
        slow = [b for b in r.plan_blocks(r.REGISTERS) if b.group == r.SLOW and b.address < 60]
        self.assertEqual([(b.address, b.count) for b in slow], [(9, 1), (13, 8), (25, 20), (49, 8)])

    def test_fast_values_need_few_requests(self):
        fast = [b for b in r.plan_blocks(r.REGISTERS) if b.group == r.FAST]
        self.assertEqual([b.address for b in fast], [330, 351, 372, 387, 408, 420])
        self.assertEqual(next(b for b in fast if b.address == 387).count, 4)

    def test_ems_registers_only_on_request(self):
        self.assertFalse(any(x.table == r.HOLDING for x in r.registers_for(False)))
        self.assertTrue(all(940 > x.address >= 930 for x in r.registers_for(True) if x.table == r.HOLDING))

    def test_decode_block_and_split(self):
        block = next(b for b in r.plan_blocks(r.REGISTERS) if b.address == 387)
        values = r.decode_block(block, [1200, 0, 0, 800])
        self.assertEqual(values, {"pv1_power": 1200, "pv2_power": 800})
        singles = r.split_block(block)
        self.assertEqual([(b.address, b.count) for b in singles], [(387, 1), (390, 1)])


class SetpointTest(unittest.TestCase):
    def test_clamps_to_reported_limits(self):
        self.assertEqual(r.clamp_setpoint(8000, 5000, 6000), 5000)
        self.assertEqual(r.clamp_setpoint(-8000, 5000, 6000), -6000)
        self.assertEqual(r.clamp_setpoint(3000, None, None), 3000)
        self.assertEqual(r.clamp_setpoint(-20000, None, None), -r.SETPOINT_LIMIT)

    def test_twos_complement(self):
        self.assertEqual(r.to_register(-1500), 0xFA24)
        self.assertEqual(r.to_register(1500), 1500)


if __name__ == "__main__":
    unittest.main()
