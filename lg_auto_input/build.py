"""Reproduce the revision 2 input-selection change offline."""

from hashlib import sha256

from .bundle import pack, verify
from .checks import crc, crc16, require
from .deflate_map import parse
from .policy import CALLS, fragments, jal

# The first 448 KiB of stock executable code, excluding flash metadata.
# This is a build compatibility check. Whole-chip hashes stay with the owner.
CODE_SHA256 = "4742a621dbebd28bfbcb1a2056dbf48aa276fbe39e5eb5251208d23cd583826c"
TAG = b"LG 0304 - local automatic input selection - revision 2\x00"
TAG_OFFSET = 0x229C0
SITES = (0x22000, 0x44000, 0x45000)


def replace_calls(d, old_app, app):
    base = 0x23880
    part = bytearray(d[base:0xB22F5])
    lower = min(CALLS) - 0x203800
    upper = max(CALLS) - 0x203800 + 4
    tokens, refs = parse(bytes(part), lower, upper)
    for address, (was, now) in CALLS.items():
        k = address - 0x203800
        prev = jal(address, was)
        new = jal(address, now)
        require(
            old_app[k + 0x3800 : k + 0x3804] == prev,
            "Unrecognized original instruction",
        )
        for _, ref, n in refs:
            require(
                ref >= k + 4 or ref + n <= k,
                "A back reference depends on the selected instruction",
            )
        ts = [t for t in tokens if k <= t[0] < k + 4]
        require(
            len(ts) == 4 and all(t[3][0] == "byte" for t in ts),
            "The instruction is not four literal bytes",
        )
        require(bytes(t[3][1] for t in ts) == prev, "Old literal mismatch")
        table = ts[0][-1]
        p = ts[0][1]
        require(
            all(token[-1] is table for token in ts), "Call crossed a compression block"
        )
        for b in new:
            require(table.lens[b] != 0, "Missing Huffman code")
            for n in range(table.lens[b] - 1, -1, -1):
                mask = 1 << (p & 7)
                if (table.codes[b] >> n) & 1:
                    part[p >> 3] |= mask
                else:
                    part[p >> 3] &= ~mask
                p += 1
        require(p == ts[-1][2], "Changed stream length")
        app[k + 0x3800 : k + 0x3804] = new
    d[base:0xB22F5] = part


def footer(d, orig):
    # The LG header and trailer live in different flash sectors. Include
    # standard CRC balancing bytes in this local extension so both can stay
    # byte-identical. Verify the whole image with the normal packer afterward.
    pos = TAG_OFFSET + len(TAG)
    stop = 0x450D0
    require(
        0x22900 <= pos < 0x22FF0 and orig[pos : pos + 6] == bytes(6),
        "Wrong reserved area",
    )

    def pair(data):
        return (crc16(data) << 32) | crc(data)

    delta = bytes(a ^ b for a, b in zip(d[0x22000:stop], orig[0x22000:stop]))
    value = pair(delta)
    basis = {}
    for i in range(48):
        n = 1 << i
        basis_crc = pair(n.to_bytes(6, "little") + bytes(stop - pos - 6))
        while basis_crc:
            top = basis_crc.bit_length() - 1
            if top not in basis:
                basis[top] = (basis_crc, n)
                break
            c, v = basis[top]
            basis_crc ^= c
            n ^= v
    n = 0
    while value:
        require(
            value.bit_length() - 1 in basis,
            "Cannot preserve existing container checksums",
        )
        c, v = basis[value.bit_length() - 1]
        value ^= c
        n ^= v
    d[pos : pos + 6] = n.to_bytes(6, "little")


def build(orig):
    """Return a rebuilt image and its decoded application, entirely in memory."""
    old_app = verify(orig)
    app = bytearray(old_app)
    d = bytearray(orig)
    require(
        sha256(old_app[0x3800:0x73800]).hexdigest() == CODE_SHA256,
        "Unsupported application code or already patched",
    )
    require(orig == pack(orig), "Original round trip failed")
    replace_calls(d, old_app, app)
    for addr, b in fragments().items():
        off = addr - 0x200000
        require(0x2100 <= off <= 0x2940 - len(b), "Unreserved extension address")
        require(
            app[off : off + len(b)] == bytes(len(b)), "Extension would overwrite data"
        )
        app[off : off + len(b)] = b
        d[0x20080 + off : 0x20080 + off + len(b)] = b
    require(
        orig[TAG_OFFSET : TAG_OFFSET + len(TAG) + 6] == bytes(len(TAG) + 6),
        "Tag location not free",
    )
    d[TAG_OFFSET : TAG_OFFSET + len(TAG)] = TAG
    footer(d, orig)
    k = TAG_OFFSET - 0x20080
    app[k : k + len(TAG) + 6] = d[TAG_OFFSET : TAG_OFFSET + len(TAG) + 6]
    data = pack(d)
    require(
        data == d, "Would require writing a checksum outside the application sectors"
    )
    runtime = verify(data)
    require(runtime == app, "The decoded application has unintended edits")
    touched = tuple(
        x
        for x in range(0, len(orig), 0x1000)
        if orig[x : x + 0x1000] != data[x : x + 0x1000]
    )
    require(touched == SITES, "Unexpected flash sector")
    require(
        orig[:0x22107] == data[:0x22107] and orig[0x450D0:] == data[0x450D0:],
        "Unrelated data changed",
    )
    require(
        sum(a != b for a, b in zip(orig, data)) == 459,
        "Unexpected revision 2 byte count",
    )
    return data, runtime
