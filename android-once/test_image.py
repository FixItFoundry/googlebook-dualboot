import struct
import unittest
import zlib

from image import A_ATTR, ARMED, BASE, PARTITIONS, trial_tables, validate_baseline


class MoonstoneGPT(unittest.TestCase):
    def test_one_entry_changes_and_both_copies_must_validate(self):
        sectors = 32768
        entries = bytearray(128 * 128)
        for index, label in {**PARTITIONS, 24: "misc"}.items():
            pos = (index - 1) * 128 + 56
            name = label.encode("utf-16le")
            entries[pos:pos+len(name)] = name
        struct.pack_into("<Q", entries, A_ATTR, (BASE << 48) | 4)
        struct.pack_into("<Q", entries, A_ATTR+128, 0x10e << 48)

        def header(current, other, array):
            h = bytearray(512)
            h[:8] = b"EFI PART"
            struct.pack_into("<II", h, 8, 0x10000, 92)
            struct.pack_into("<QQ", h, 24, current, other)
            struct.pack_into("<QIII", h, 72, array, 128, 128, zlib.crc32(entries))
            struct.pack_into("<I", h, 16, zlib.crc32(h[:92]))
            return bytes(h)

        baseline = bytes(512) + header(1, sectors-1, 2) + entries, entries + header(sectors-1, 1, sectors-33)
        validate_baseline(baseline, sectors)
        for flags in (ARMED, 0, 1, 0x11):
            with self.subTest(flags=flags):
                primary, backup = trial_tables(baseline, flags)
                expected = entries.copy()
                struct.pack_into("<Q", expected, A_ATTR, (flags << 48) | 4)
                self.assertEqual(primary[1024:], expected)
                self.assertEqual(backup[:-512], expected)
                for h in (primary[512:1024], backup[-512:]):
                    self.assertEqual(struct.unpack_from("<I", h, 88)[0], zlib.crc32(expected))
                    self.assertEqual(struct.unpack_from("<I", h, 16)[0],
                                     zlib.crc32(h[:16] + bytes(4) + h[20:92]))
                self.assertEqual(trial_tables((primary, backup), BASE), baseline)
        menu = trial_tables(baseline, ARMED, menu=True)
        for n, flags in ((13, ARMED), (14, 0x10e), (15, ARMED), (16, 0x10e)):
            self.assertEqual(struct.unpack_from("<Q", menu[0], 1024+(n-1)*128+48)[0], flags << 48)
        self.assertEqual(menu[0][1024:], menu[1][:-512])
        self.assertNotEqual(menu, trial_tables(baseline, ARMED))
        with self.assertRaises(ValueError):
            validate_baseline((primary, baseline[1]), sectors)


if __name__ == "__main__":
    unittest.main()
