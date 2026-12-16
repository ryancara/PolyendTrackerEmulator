import struct
import unittest

from probe import FLASH, load


def record(kind, payload=b"", offset=0):
    msg = struct.pack(">BHB", len(payload), offset, kind) + payload
    return b":" + (msg + bytes([-sum(msg) & 255])).hex().encode() + b"\r\n"


class LoaderTests(unittest.TestCase):
    def test_profile(self):
        pc = FLASH + 9
        sp = 0x20058000
        data = struct.pack("<IIH", sp, pc, 0xbf00)
        base = record(4, b"\x60\x03")
        body = base + record(0, data)
        eof = record(1)
        image = body + record(5, struct.pack(">I", pc)) + eof
        self.assertEqual(load(image), (data, sp, pc))
        for bad in [body, image + eof, image.replace(b"6003", b"6002"),
                    body + record(0, data) + eof, base + record(0, data, 2) + eof,
                    body + record(5, struct.pack(">I", pc + 2)) + eof,
                    base + record(0, struct.pack("<IIH", sp, pc - 1, 0)) + eof,
                    base + record(0, struct.pack("<IIH", 0, pc, 0)) + eof]:
            with self.subTest(image=bad), self.assertRaises(ValueError):
                load(bad)
