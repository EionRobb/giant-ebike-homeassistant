"""Small telemetry-only Giant GEV codec, derived from RideControl 2.1.0.

Reporting and page-zero layout verified on Explore E+1 2023.
Source references and known limitations are in RESEARCH.txt.
"""

from functools import reduce
from operator import xor

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SERVICE = "4d500001-4745-5630-3031-e50e24dcca9e"
WRITE = "4d500002-4745-5630-3031-e50e24dcca9e"
NOTIFY = "4d500003-4745-5630-3031-e50e24dcca9e"
BATTERY_SERVICE = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL = "00002a19-0000-1000-8000-00805f9b34fb"

# Public protocol key table from RideControl C9/a.java. Requests use index zero;
# the bike selects the acknowledgement key using packet byte 18.
KEY_ZERO = bytes.fromhex("39fad4c39342ae4142a9a77789a113af")
KEYS = tuple(bytes.fromhex(key) for key in (
    "39fad4c39342ae4142a9a77789a113af",
    "30ec00bd96f72145d846b09a8729a637",
    "6e0de7e304ae672fe4a0bc3ff5044d21",
    "b0b9c47a626767d09d40e482e2d765ee",
    "5d2cb8e004b06357b07592f4b26184c1",
    "0d5e2f33968a63ee5ef1fe060e29cef6",
    "58ed11d1f8828222e88622635bc888c1",
    "13ef0a9851fff35521f206c0aad5d606",
    "8718a0efea5ab735ecbf1da1a239198b",
    "a64cd4197ae3994c191ecc9826b9708d",
    "faac80644bf846dddf7cd0fa1985ac0b",
    "2898f98144b6c30964067ebf27156b2b",
    "17cb163614ab6aa3e84d26874c0fd347",
    "2af55769ae8ac80d3b45adaf35edaa06",
    "e7c22e96b074719ccf19161c694179f0",
    "96b5f68aabdfe4b87d6e656751cdf39e",
))
COMMANDS = {"connect": 0x02, "riding": 0x1B, "disconnect": 0x21,
            "read_speed_profile": 0xC0, "read_motor_speed_limit": 0xC2}


def command(name: str) -> bytes:
    """Encode session, fitness mode and reporting requests; no bike controls."""
    if name in ("reporting_on", "reporting_off"):
        body = b"\xfb\x22" + bytes([name == "reporting_on"])
        return body + bytes([reduce(xor, body, 0)])
    index = 1 if name == "fitness" else 0
    plain = b"\x1a\x01\x01" + bytes(13) if name == "fitness" else bytes([COMMANDS[name]]) + bytes(15)
    encryptor = Cipher(algorithms.AES(KEYS[index]), modes.ECB()).encryptor()
    body = b"\xfb\x21" + encryptor.update(plain) + encryptor.finalize() + bytes([index])
    return body + bytes([reduce(xor, body, 0)])


def _decode_response(packet: bytes) -> bytes | None:
    """Decrypt an FC21 response using its explicit response key.

    Use the explicit response key index; reject indices outside the APK table.
    """
    if len(packet) != 20 or packet[:2] != b"\xfc\x21":
        return None
    if reduce(xor, packet, 0) != 0:
        raise ValueError("Invalid acknowledgement XOR checksum")
    if packet[18] >= len(KEYS):
        raise ValueError(f"Unsupported acknowledgement key index: {packet[18]}")
    decryptor = Cipher(algorithms.AES(KEYS[packet[18]]), modes.ECB()).decryptor()
    plain = decryptor.update(packet[2:18]) + decryptor.finalize()
    return plain


def decode_ack(packet: bytes) -> tuple[int, bool] | None:
    """Decode session acknowledgements; settings responses contain data instead."""
    plain = _decode_response(packet)
    if plain is None or plain[0] in (0xC0, 0xC2):
        return None
    return plain[0], plain[2] == 1


def decode_speed_settings(packet: bytes) -> dict | None:
    """Read stored settings, without inferring the actual assist cutoff or flag meaning."""
    plain = _decode_response(packet)
    if plain is None:
        return None
    if plain[0] == 0xC0:
        if plain[1] != 5:
            raise ValueError("Invalid speed profile length")
        return {
            "speed_profile_flags": plain[2],
            "speed_profile_start_kmh": int.from_bytes(plain[3:5], "little") / 10,
            "speed_profile_end_kmh": int.from_bytes(plain[5:7], "little") / 10,
        }
    if plain[0] == 0xC2:
        if plain[1] != 2:
            raise ValueError("Invalid motor speed limit length")
        return {"motor_speed_limit_kmh": int.from_bytes(plain[2:4], "little") / 100}
    return None


def battery_percent(value: bytes) -> int:
    """Reject malformed values and reserved/unknown battery percentages."""
    if len(value) != 1 or value[0] > 100:
        raise ValueError(f"Invalid battery percentage: {value.hex()}")
    return value[0]


def decode_telemetry(packet: bytes) -> dict | None:
    """Decode paged TD23 page zero, following ARM64 RideControl 0x79482c.

    Other pages carry different fields and must not overwrite page-zero data.
    Torque follows the app's signed conversion and negative-value clamp.
    """
    if len(packet) != 20 or packet[:2] != b"\xfc\x23":
        return None
    if reduce(xor, packet, 0) != 0:
        raise ValueError("Invalid telemetry XOR checksum")
    if packet[3] != 0x40 or packet[2] != 17:
        return None
    payload = packet[4:19]
    return {
        "battery_percent": battery_percent(payload[14:15]),
        "speed_kmh": int.from_bytes(payload[0:2], "little") / 10,
        "torque_nm": max(0, int.from_bytes(payload[2:4], "little", signed=True)) / 10,
        "cadence_rpm": int.from_bytes(payload[4:6], "little") / 10,
        "distance_km": int.from_bytes(payload[8:10], "little") / 10,
        "power_w": int.from_bytes(payload[12:14], "little") / 100,
    }
