"""CRC routines used by the LG container. No files or device interfaces."""

import struct


def require(condition, message):
    """Keep integrity checks active even when Python runs with -O."""
    if not condition:
        raise ValueError(message)


def table(width, polynomial):
    top_bit = 1 << (width - 1)
    mask = (top_bit << 1) - 1
    entries = []
    for value in range(256):
        state = value << (width - 8)
        for _ in range(8):
            carry = state & top_bit
            state = (state << 1) & mask
            if carry:
                state ^= polynomial
        entries.append(state)
    return entries


CRC16 = table(16, 0x8005)
CRC32 = table(32, 0x04C11DB7)


def crc16(data):
    state = 0
    for byte in data:
        state = ((state << 8) & 0xFFFF) ^ CRC16[byte ^ (state >> 8)]
    return state


def crc(data):
    state = 0
    for byte in data:
        state = ((state << 8) & 0xFFFFFFFF) ^ CRC32[byte ^ (state >> 24)]
    return state


def sections(data):
    """Read the ten indexed section payloads and their trailing CRC16 values."""
    seen = set()
    for i in range(10):
        number, start, size, _ = struct.unpack_from(">HIIB", data, 0x2208E + 11 * i)
        end = start + size
        require(number not in seen, "Duplicate section identifier")
        require(size >= 2 and end <= 0xC5A58, "Section outside the container")
        seen.add(number)
        yield number, data[start : end - 2], int.from_bytes(data[end - 2 : end], "big")
