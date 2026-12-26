import struct
import zlib
from unittest import SkipTest

from django.test import SimpleTestCase
from exams.services.scan_archives import _archive_library, extract_rar_scan_files


def rar_header(payload):
    return struct.pack("<H", zlib.crc32(payload) & 0xffff) + payload


def rar_entry(name, data):
    name = name.encode("utf-8")
    payload = struct.pack("<BHHIIBIIBBHI", 0x74, 0x8000, 32 + len(name),
                          len(data), len(data), 3, zlib.crc32(data) & 0xffffffff,
                          0, 20, 0x30, len(name), 0x20) + name
    return rar_header(payload) + data


def sample_rar():
    return (b"Rar!\x1a\x07\x00" + rar_header(struct.pack("<BHHHI", 0x73, 0, 13, 0, 0))
            + rar_entry("folder/one.jpg", b"first") + rar_entry("two.png", b"second")
            + rar_entry("note.txt", b"ignore") + rar_header(struct.pack("<BHH", 0x7b, 0, 7)))


class ScanArchiveTests(SimpleTestCase):
    def test_rar_images_read_in_memory(self):
        try:
            _archive_library()
        except ValueError as exc:
            raise SkipTest(str(exc))
        files = extract_rar_scan_files(sample_rar(), lambda n: n.endswith((".jpg", ".png")))
        self.assertEqual(files, [("one.jpg", b"first"), ("two.png", b"second")])

    def test_invalid_rar_rejected(self):
        with self.assertRaisesRegex(ValueError, "haqiqiy RAR"):
            extract_rar_scan_files(b"not an archive", lambda _: True)
