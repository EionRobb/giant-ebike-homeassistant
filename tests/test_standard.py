import importlib.util
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).parents[1] / "custom_components" / "giant_ebike"
spec = importlib.util.spec_from_file_location("standard", ROOT / "standard.py")
standard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(standard)


class StandardTests(unittest.TestCase):
    def test_csc_optional_fields_and_truncation(self):
        packet = b"\x03" + struct.pack("<IHHH", 123456, 65530, 65535, 65500)
        self.assertEqual(standard.decode_csc(packet), {"wheel": (123456, 65530), "crank": (65535, 65500)})
        for length in range(len(packet)):
            with self.assertRaises(ValueError):
                standard.decode_csc(packet[:length])
        self.assertEqual(standard.decode_csc(b"\x00"), {})
        with self.assertRaises(ValueError):
            standard.decode_csc(b"\x04")

    def test_cadence_rollover_and_no_invented_stationary_value(self):
        self.assertEqual(standard.cadence((65535, 65000), (0, 488)), 60)
        self.assertIsNone(standard.cadence((10, 100), (10, 100)))
        self.assertIsNone(standard.cadence((10, 100), (500, 101)))

    def test_power_signed_and_short_packets(self):
        self.assertEqual(standard.decode_power(b"\x00\x00\xfa\x00"), 250)
        self.assertEqual(standard.decode_power(b"\x00\x00\xff\xff"), -1)
        with self.assertRaises(ValueError):
            standard.decode_power(b"\x00\x00\x00")
        with self.assertRaises(ValueError):
            standard.decode_power(b"\x10\x00\xfa\x00")
