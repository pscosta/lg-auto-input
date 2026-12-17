"""Locate literal bit ranges and back-references in a raw DEFLATE stream.

Only tokens intersecting the requested output window are kept. Stored blocks
supply history but have no Huffman literals that the patcher can rewrite.
"""

import zlib

from .checks import require

LIMIT = 0x1B4728
LENGTHS = (
    3,
    4,
    5,
    6,
    7,
    8,
    9,
    10,
    11,
    13,
    15,
    17,
    19,
    23,
    27,
    31,
    35,
    43,
    51,
    59,
    67,
    83,
    99,
    115,
    131,
    163,
    195,
    227,
    258,
)
ORDER = (16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15)


class Bits:
    def __init__(self, data):
        self.data = data + bytes(2)
        self.limit = len(data) * 8
        self.i = 0

    def get(self, n):
        pos = self.i
        self.i += n
        if self.i > self.limit:
            raise ValueError("Truncated DEFLATE data")
        k = pos >> 3
        d = self.data
        return ((d[k] | (d[k + 1] << 8) | (d[k + 2] << 16)) >> (pos & 7)) & (
            (1 << n) - 1
        )


class Table:
    def __init__(self, lens):
        self.lens = lens
        self.words = {}
        self.codes = {}
        code = 0
        for width in range(1, max(lens) + 1):
            code <<= 1
            for symbol, length in enumerate(lens):
                if length == width:
                    require(code < (1 << width), "Oversubscribed Huffman tree")
                    self.words[width, code] = symbol
                    self.codes[symbol] = code
                    code += 1

    def read(self, source):
        word = 0
        for width in range(1, 16):
            word = (word << 1) | source.get(1)
            symbol = self.words.get((width, word))
            if symbol is not None:
                return symbol
        raise ValueError("Invalid Huffman code")


def tables(s, kind):
    if kind == 1:
        return Table([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8), Table([5] * 32)
    require(kind == 2, "Reserved DEFLATE block")
    literals, distances, count = s.get(5) + 257, s.get(5) + 1, s.get(4) + 4
    require(literals <= 286 and distances <= 30, "Reserved Huffman symbols")
    lengths = [0] * 19
    for i in ORDER[:count]:
        lengths[i] = s.get(3)
    tree = Table(lengths)
    lens = []
    while len(lens) < literals + distances:
        sym = tree.read(s)
        if sym < 16:
            lens.append(sym)
        elif sym == 16:
            require(lens, "Missing previous length")
            lens += [lens[-1]] * (s.get(2) + 3)
        elif sym == 17:
            lens += [0] * (s.get(3) + 3)
        else:
            lens += [0] * (s.get(7) + 11)
    require(len(lens) == literals + distances and lens[256], "Bad Huffman lengths")
    return Table(lens[:literals]), Table(lens[literals:])


def parse(data, start, end):
    """Return tokens in the output window and any copies that source it."""
    require(0 <= start < end <= LIMIT, "Invalid output window")
    s = Bits(data)
    out = bytearray()
    last = 0
    tokens = []
    refs = []
    while not last:
        last = s.get(1)
        kind = s.get(2)
        if kind == 0:
            s.i = (s.i + 7) & ~7
            length = s.get(16)
            require(s.get(16) == 65535 - length, "Invalid stored length")
            require(len(out) + length <= LIMIT, "Output too large")
            for _ in range(length):
                out.append(s.get(8))
            continue
        lit, dist = tables(s, kind)
        while True:
            pos = s.i
            at = len(out)
            sym = lit.read(s)
            if sym == 256:
                break
            if sym < 256:
                out.append(sym)
                descr = ("byte", sym)
            else:
                require(sym <= 285, "Reserved length")
                length = LENGTHS[sym - 257] + s.get(
                    0 if sym == 285 else max(0, (sym - 261) // 4)
                )
                ds = dist.read(s)
                require(ds < 30, "Reserved distance")
                nb = max(0, (ds // 2) - 1)
                back = (ds + 1 if ds < 4 else (2 + (ds & 1)) * (1 << nb) + 1) + s.get(
                    nb
                )
                require(0 < back <= at, "Invalid back reference")
                descr = ("ref", at - back, length)
                if at - back < end and at - back + length > start:
                    refs.append((at, at - back, length))
                for _ in range(length):
                    out.append(out[-back])
            require(len(out) <= LIMIT, "Output too large")
            if start < len(out) and end > at:
                tokens.append((at, pos, s.i, descr, lit))
    require(
        (s.i + 7) // 8 == len(data) and end <= len(out), "Unexpected DEFLATE bounds"
    )
    try:
        verify = zlib.decompressobj(-15)
        decoded = verify.decompress(data, LIMIT + 1)
    except zlib.error as exc:
        raise ValueError("DEFLATE cross-check failed") from exc
    require(
        verify.eof and not verify.unused_data and out == decoded,
        "DEFLATE cross-check failed",
    )
    return tokens, refs
