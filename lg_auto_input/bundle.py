"""Decode and validate a 1 MiB image supplied by the owner."""

import struct
import zlib

from .checks import crc, crc16, require, sections


def application_crc(data):
    return crc16(data[0x10000:0x10014] + bytes(4) + data[0x10018:0xB22F9])


def pack(data):
    d = bytearray(data)
    struct.pack_into(">H", d, 0xB22F9, application_crc(d))
    struct.pack_into("<I", d, 0x10014, crc(d[0x20080:0xB22FB]))
    struct.pack_into(">I", d, 0xC5A58, crc(d[:0xC5A58]))
    return bytes(d)


def verify(d):
    require(len(d) == 0x100000, "Wrong device capacity")
    require(d[0x21198:0x211A0] == b"27UD58P\0", "Wrong model code")
    require(d[0x21180:0x21184] == bytes.fromhex("7856aa55"), "Wrong signature")
    require(
        struct.unpack_from("<4I", d, 0x10000) == (0x20080, 0x200000, 0x29227B, 0xB22FB),
        "Application location changed",
    )
    require(
        struct.unpack_from("<I", d, 0x10020)[0] == 0xC5A58, "Package length changed"
    )
    require(
        d[0x211C7:0x211CE] == bytes.fromhex("beadde7b220900"),
        "Application header changed",
    )
    require(
        application_crc(d) == int.from_bytes(d[0xB22F9:0xB22FB], "big"),
        "Application CRC16 mismatch",
    )
    require(
        crc(d[0x20080:0xB22FB]) == int.from_bytes(d[0x10014:0x10018], "little"),
        "Application CRC32 mismatch",
    )
    require(crc(d[:0xC5A5C]) == 0, "Package CRC32 mismatch")
    require(
        d[0x22080:0x2208E] == bytes.fromhex("54454c0958336900007b0000000a"),
        "Unexpected table",
    )
    for ix, q, want in sections(d):
        require(crc16(q) == want, f"Section {ix:04x} integrity mismatch")
    stream = zlib.decompressobj(-15)
    try:
        code = stream.decompress(d[0x23880:0xB22F5], 0x1B4729)
    except zlib.error as error:
        raise ValueError("Malformed compressed application") from error
    require(
        stream.eof and not stream.unused_data and not stream.unconsumed_tail,
        "Unexpected DEFLATE length",
    )
    require(
        len(code) == 0x1B4728 == int.from_bytes(d[0xB22F5:0xB22F9], "little"),
        "Unpacked size mismatch",
    )
    return d[0x20080:0x23880] + code
