import struct
import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

from pranataru_gateway import PMS7003FrameParser, parse_pms7003_frame


def build_frame(values):
    if len(values) != 13:
        raise ValueError("PMS7003 frame needs exactly 13 values")
    frame = bytearray(b"\x42\x4d")
    frame.extend(struct.pack(">H", 28))
    frame.extend(struct.pack(">13H", *values))
    checksum = sum(frame) & 0xFFFF
    frame.extend(struct.pack(">H", checksum))
    return bytes(frame)


class Pms7003ParserTest(unittest.TestCase):
    def test_valid_frame_maps_atmospheric_and_particle_fields(self):
        values = [11, 22, 33, 10, 20, 30, 1000, 800, 600, 400, 200, 100, 0]
        reading = parse_pms7003_frame(build_frame(values), recorded_at="2026-07-01T00:00:00.000Z")

        self.assertEqual(reading.pm1_0_cf1, 11)
        self.assertEqual(reading.pm2_5_cf1, 22)
        self.assertEqual(reading.pm10_cf1, 33)
        self.assertEqual(reading.pm1_0, 10)
        self.assertEqual(reading.pm2_5, 20)
        self.assertEqual(reading.pm10, 30)
        self.assertEqual(reading.particles_03um, 1000)
        self.assertEqual(reading.particles_100um, 100)
        self.assertEqual(reading.recorded_at, "2026-07-01T00:00:00.000Z")

    def test_invalid_checksum_is_rejected(self):
        frame = bytearray(build_frame([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 0]))
        frame[-1] ^= 0xFF

        with self.assertRaises(ValueError):
            parse_pms7003_frame(bytes(frame))

    def test_stream_parser_handles_fragmented_frame(self):
        parser = PMS7003FrameParser()
        frame = build_frame([2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 0])

        self.assertEqual(parser.feed(b"noise" + frame[:9]), [])
        readings = parser.feed(frame[9:])

        self.assertEqual(len(readings), 1)
        self.assertEqual(readings[0].pm2_5, 10)

    def test_stream_parser_skips_bad_frame_and_keeps_next_valid_frame(self):
        parser = PMS7003FrameParser()
        bad = bytearray(build_frame([1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0]))
        bad[-1] ^= 0xAA
        good = build_frame([3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 0])

        readings = parser.feed(bytes(bad) + good)

        self.assertEqual(len(readings), 1)
        self.assertEqual(readings[0].pm2_5, 15)


if __name__ == "__main__":
    unittest.main()
