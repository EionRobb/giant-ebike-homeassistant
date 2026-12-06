"""Decode Bluetooth SIG CSC and Cycling Power measurements."""
import struct


def decode_csc(raw):
    if not raw or raw[0] & ~3:
        raise ValueError("Invalid CSC flags")
    offset = 1
    result = {}
    for flag, key, fmt in ((1, "wheel", "<IH"), (2, "crank", "<HH")):
        if raw[0] & flag:
            size = struct.calcsize(fmt)
            if len(raw) < offset + size:
                raise ValueError("Truncated CSC measurement")
            result[key] = struct.unpack_from(fmt, raw, offset)
            offset += size
    if len(raw) != offset:
        raise ValueError("Unexpected CSC measurement length")
    return result


def cadence(previous, current):
    """Event time rolls over every 64 seconds; call only within one short session."""
    count = (current[0] - previous[0]) % 65536
    ticks = (current[1] - previous[1]) % 65536
    if ticks == 0 or count == 0:
        return None
    rpm = count * 60 * 1024 / ticks
    return round(rpm, 1) if rpm <= 250 else None


def decode_power(raw):
    if len(raw) < 4:
        raise ValueError("Truncated Cycling Power measurement")
    flags = int.from_bytes(raw[:2], "little")
    if flags & 0xE000:
        raise ValueError("Reserved Cycling Power flags")
    size = 4 + sum(size for bit, size in (
        (0, 1), (2, 2), (4, 6), (5, 4), (6, 4), (7, 4),
        (8, 3), (9, 2), (10, 2), (11, 2)
    ) if flags & (1 << bit))
    if len(raw) < size:
        raise ValueError("Truncated optional Cycling Power fields")
    # Only instantaneous power is decoded; optional flag fields are ignored.
    return struct.unpack_from("<h", raw, 2)[0]
