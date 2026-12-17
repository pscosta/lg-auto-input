"""Public fixtures and failure cases. No LG images needed."""

import hashlib
import os
import tempfile
import unittest
import zlib
from pathlib import Path

from lg_auto_input.__main__ import ROOT, SIZE, check_digest, export, read_image
from lg_auto_input.build import TAG, TAG_OFFSET, build, footer
from lg_auto_input.bundle import verify
from lg_auto_input.checks import crc, crc16, require
from lg_auto_input.deflate_map import parse
from lg_auto_input.policy import CALLS, Routine, fragments, jal
from lg_auto_input.runner import fixture


class TestValidation(unittest.TestCase):
    def test_crc_vectors(self):
        self.assertEqual(crc(b"123456789"), 0x89A1897F)
        self.assertEqual(crc16(b"123456789"), 0xFEE8)
        self.assertEqual(crc(b""), 0)
        self.assertEqual(crc16(b""), 0)

    def test_guard(self):
        with self.assertRaisesRegex(ValueError, "active"):
            require(False, "active")

    def test_wrong_device(self):
        with self.assertRaisesRegex(ValueError, "capacity"):
            verify(bytes(1))
        with self.assertRaisesRegex(ValueError, "model"):
            build(bytes(SIZE))
        invalid = bytearray(SIZE)
        invalid[0x21198:0x211A0] = b"27UD58P\0"
        with self.assertRaisesRegex(ValueError, "signature"):
            verify(invalid)

    def test_crc_padding(self):
        source = bytes(0x45100)
        data = bytearray(source)
        data[0x22210:0x22216] = b"change"
        data[0x450CF] = 3
        footer(data, source)
        self.assertEqual((crc(data), crc16(data)), (0, 0))
        off = TAG_OFFSET + len(TAG)
        self.assertNotEqual(data[off : off + 6], bytes(6))


class TestDeflate(unittest.TestCase):
    def test_stream_types(self):
        raw = bytes(range(256)) * 10 + b"mississippi" * 800
        for level, strategy in [(0, 0), (6, zlib.Z_FIXED), (9, 0)]:
            with self.subTest(level=level):
                c = zlib.compressobj(level, zlib.DEFLATED, -15, 8, strategy)
                packed = c.compress(raw) + c.flush()
                tokens, refs = parse(packed, 0, 20)
                if level == 0:
                    self.assertFalse(tokens or refs)
                else:
                    self.assertTrue(refs)
                    self.assertEqual(tokens[0][3], ("byte", 0))
                    self.assertTrue(
                        all(isinstance(n, int) for ref in refs for n in ref)
                    )

    def test_corruption(self):
        for packed in (b"", b"\x07", b"\x01\x01\x00\x00\x00", b"\x03\x00\x00"):
            with self.subTest(packed=packed), self.assertRaises(ValueError):
                parse(packed, 0, 1)


class TestPolicy(unittest.TestCase):
    def test_generated_ranges(self):
        image = fixture()
        self.assertEqual(len(image), 1802024)
        ranges = set()
        for address, code in fragments().items():
            start = address - 0x200000
            self.assertTrue(0x2100 <= start < start + len(code) <= 0x2940)
            self.assertEqual(image[start : start + len(code)], code)
            span = set(range(start, start + len(code)))
            self.assertFalse(ranges & span)
            ranges.update(span)
        for address, (_, dest) in CALLS.items():
            pos = address - 0x200000
            self.assertEqual(image[pos : pos + 4], jal(address, dest))
            ranges.update(range(pos, pos + 4))
        self.assertEqual(
            sum(bool(byte) for byte in image), sum(bool(image[i]) for i in ranges)
        )

    def test_branch_bounds(self):
        with self.assertRaises(ValueError):
            jal(0, 1 << 24)
        routine = Routine(0)
        routine.goto("far")
        routine.buf.extend(bytes(4096))
        routine.mark("far")
        with self.assertRaises(ValueError):
            routine.finish()


class TestPrivateFiles(unittest.TestCase):
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "SHA256SUMS"
            src = Path(folder) / "test.bin"
            line = hashlib.sha256(b"test").hexdigest() + "  test.bin\n"
            manifest.write_text(line)
            check_digest(src, b"test", manifest)
            with self.assertRaises(ValueError):
                check_digest(src, b"other", manifest)
            manifest.write_text(line * 2)
            with self.assertRaises(ValueError):
                check_digest(src, b"test", manifest)

    def test_new_file_only(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.private"
            data = bytes(SIZE)
            export(path, data)
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                export(path, b"never overwrite")
            self.assertEqual(read_image(path), data)
            with self.assertRaises(ValueError):
                export(path.with_suffix(".bin"), data)
            with self.assertRaises(ValueError):
                export(ROOT / "test.private", data)
            (path.parent / ".git").mkdir()
            with self.assertRaises(ValueError):
                export(path.parent / "other.private", data)
