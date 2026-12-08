"""Offline protocol checks. These do not establish hardware compatibility."""

import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / 'custom_components' / 'giant_ebike'))

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from gev import KEYS, KEY_ZERO, battery_percent, command, decode_ack, decode_telemetry, decode_speed_settings


class CodecTests(unittest.TestCase):
    def test_captured_explore_key_one_acknowledgements(self):
        self.assertEqual(decode_ack(bytes.fromhex("fc21ceee95f761c810f874529aa7563182230102")), (2, True))
        self.assertEqual(decode_ack(bytes.fromhex("fc21f7df0dd56b8622d1bad6e9a0fed42a4a015d")), (33, True))

    def test_all_explicit_key_indices_and_invalid_index(self):
        for index, key in enumerate(KEYS):
            encoder = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
            body = b"\xfc\x21" + encoder.update(b"\x02\x00\x01" + bytes(13)) + encoder.finalize() + bytes([index])
            checksum = 0
            for byte in body:
                checksum ^= byte
            self.assertEqual(decode_ack(body + bytes([checksum])), (2, True))
        body = b"\xfc\x21" + bytes(16) + b"\x10"
        checksum = 0
        for byte in body:
            checksum ^= byte
        with self.assertRaises(ValueError):
            decode_ack(body + bytes([checksum]))

    def test_command_layout_and_plaintext(self):
        for name, opcode in (("connect", 2), ("riding", 27), ("disconnect", 33),
                             ("read_speed_profile", 0xC0), ("read_motor_speed_limit", 0xC2)):
            packet = command(name)
            self.assertEqual(len(packet), 20)
            self.assertEqual(packet[:2], b"\xfb\x21")
            self.assertEqual(packet[18], 0)
            checksum = 0
            for byte in packet:
                checksum ^= byte
            self.assertEqual(checksum, 0)
            decoder = Cipher(algorithms.AES(KEY_ZERO), modes.ECB()).decryptor()
            self.assertEqual(decoder.update(packet[2:18]) + decoder.finalize(),
                             bytes([opcode]) + bytes(15))

    def test_ack_and_corruption(self):
        encoder = Cipher(algorithms.AES(KEY_ZERO), modes.ECB()).encryptor()
        body = b"\xfc\x21" + encoder.update(b"\x02\x00\x01" + bytes(13)) + encoder.finalize() + b"\x00"
        checksum = 0
        for byte in body:
            checksum ^= byte
        packet = body + bytes([checksum])
        self.assertEqual(decode_ack(packet), (2, True))
        with self.assertRaises(ValueError):
            decode_ack(packet[:-1] + bytes([checksum ^ 1]))

    def test_captured_paged_telemetry(self):
        packet = bytes.fromhex("fc2311400000eeff000000000e3fc6100000453d")
        result = decode_telemetry(packet)
        self.assertEqual(result["battery_percent"], 69)
        self.assertEqual(result["speed_kmh"], 0)
        self.assertEqual(result["torque_nm"], 0)
        self.assertEqual(result["cadence_rpm"], 0)
        self.assertEqual(result["power_w"], 0)
        self.assertEqual(result["distance_km"], 1614.2)
        for other in ("fc231141007300064e069a9a1b00070000af9796",
                      "fc230b4200000000000000000000000000000096",
                      "fc230a43430000000000000000000000000000d5"):
            self.assertIsNone(decode_telemetry(bytes.fromhex(other)))
        self.assertIsNone(decode_telemetry(packet[:19]))
        with self.assertRaises(ValueError):
            decode_telemetry(packet[:-1] + bytes([packet[-1] ^ 1]))

    def test_page_zero_nonzero_units(self):
        # Synthetic movement values check scaling that a stationary capture cannot.
        payload = bytearray(15)
        payload[0:2] = (250).to_bytes(2, "little")
        payload[2:4] = (125).to_bytes(2, "little", signed=True)
        payload[4:6] = (800).to_bytes(2, "little")
        payload[12:14] = (25000).to_bytes(2, "little")
        payload[14] = 73
        body = b"\xfc\x23\x11\x40" + payload
        checksum = 0
        for byte in body:
            checksum ^= byte
        result = decode_telemetry(body + bytes([checksum]))
        self.assertEqual(result["speed_kmh"], 25)
        self.assertEqual(result["torque_nm"], 12.5)
        self.assertEqual(result["cadence_rpm"], 80)
        self.assertEqual(result["power_w"], 250)

    def test_reporting_and_fitness_requests(self):
        self.assertEqual(command("reporting_on").hex(), "fb2201d8")
        self.assertEqual(command("reporting_off").hex(), "fb2200d9")
        packet = command("fitness")
        decoder = Cipher(algorithms.AES(KEYS[1]), modes.ECB()).decryptor()
        self.assertEqual(decoder.update(packet[2:18]) + decoder.finalize(), b"\x1a\x01\x01" + bytes(13))

    def test_percentage_boundaries(self):
        self.assertEqual(battery_percent(b"\x00"), 0)
        self.assertEqual(battery_percent(b"\x64"), 100)
        for value in (b"", b"\x65", b"\xff", b"\x01\x02"):
            with self.assertRaises(ValueError):
                battery_percent(value)

    def test_control_commands_are_not_exposed(self):
        for name in ("power", "set_speed_profile", "set_motor_speed_limit"):
            with self.assertRaises(KeyError):
                command(name)

    def test_captured_speed_readback_and_corruption(self):
        profile = bytes.fromhex("fc216cc155e14187ce7e53a7f7924966359d05a1")
        motor = bytes.fromhex("fc2116dcf36927204c7a522a5444a6b39e8702da")
        self.assertEqual(decode_speed_settings(profile), {
            "speed_profile_flags": 0, "speed_profile_start_kmh": 42.0,
            "speed_profile_end_kmh": 45.0})
        self.assertEqual(decode_speed_settings(motor), {"motor_speed_limit_kmh": 45.0})
        self.assertIsNone(decode_ack(profile))
        self.assertIsNone(decode_ack(motor))
        self.assertIsNone(decode_speed_settings(profile[:19]))
        self.assertIsNone(decode_speed_settings(bytes.fromhex("fc21ceee95f761c810f874529aa7563182230102")))
        with self.assertRaises(ValueError):
            decode_speed_settings(profile[:-1] + bytes([profile[-1] ^ 1]))

    def test_speed_response_payload_lengths(self):
        for opcode, length in ((0xC0, 4), (0xC2, 1)):
            encoder = Cipher(algorithms.AES(KEY_ZERO), modes.ECB()).encryptor()
            body = b"\xfc\x21" + encoder.update(bytes([opcode, length]) + bytes(14)) + encoder.finalize() + b"\x00"
            checksum = 0
            for byte in body:
                checksum ^= byte
            with self.assertRaises(ValueError):
                decode_speed_settings(body + bytes([checksum]))


if __name__ == "__main__":
    unittest.main()
