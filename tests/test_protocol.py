"""Protocol tests. Run with: python -m unittest discover tests"""

import importlib.util
from pathlib import Path
import random
import sys
import unittest

_PATH = Path(__file__).parents[1] / "custom_components" / "dio_433_revival" / "protocol.py"
_SPEC = importlib.util.spec_from_file_location("sl433_protocol", _PATH)
protocol = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = protocol
_SPEC.loader.exec_module(protocol)

Frame = protocol.Frame


def encode(frame, t=250, long_factor=5):
    """Mirror of rf-protocols KakuCommand."""
    symbols = {
        "0": [t, -t, t, -long_factor * t],
        "1": [t, -long_factor * t, t, -t],
        "X": [t, -t, t, -t],
    }
    bits = format(frame.remote_id, "026b") + ("1" if frame.group else "0")
    bits += "X" if frame.dim is not None else ("1" if frame.on else "0")
    bits += format(frame.unit, "04b")
    if frame.dim is not None:
        bits += format(frame.dim, "04b")
    timings = [t, -11 * t]
    for bit in bits:
        timings += symbols[bit]
    return [*timings, t, -39 * t]


def random_frame(rng):
    dim = rng.randrange(16) if rng.random() < 0.3 else None
    return Frame(
        remote_id=rng.randrange(1 << 26),
        unit=rng.randrange(16),
        group=rng.random() < 0.2,
        on=None if dim is not None else rng.random() < 0.5,
        dim=dim,
    )


class DecodeTest(unittest.TestCase):
    def test_round_trip(self):
        rng = random.Random(1)
        for _ in range(3000):
            frame = random_frame(rng)
            self.assertEqual(protocol.decode(encode(frame, rng.choice((250, 260, 275)))), frame)

    def test_jitter_and_truncated_pause(self):
        """Reception ends at the last mark, without the trailing pause."""
        rng = random.Random(2)
        for _ in range(2000):
            frame = random_frame(rng)
            noisy = [int(v * rng.uniform(0.82, 1.18)) for v in encode(frame, 275)[:-1]]
            self.assertEqual(protocol.decode(noisy), frame)

    def test_leading_noise(self):
        frame = Frame(1234567, 3, on=True)
        self.assertEqual(protocol.decode([60, -90, 500, -7000, *encode(frame)]), frame)

    def test_rejects_noise_and_truncated(self):
        rng = random.Random(3)
        for _ in range(500):
            noise = [rng.randrange(50, 3000) * (1 if i % 2 == 0 else -1) for i in range(150)]
            self.assertIsNone(protocol.decode(noise))
        self.assertIsNone(protocol.decode(encode(Frame(5, 0, on=True))[:100]))
        self.assertIsNone(protocol.decode([]))


class HelpersTest(unittest.TestCase):
    def test_matches(self):
        self.assertTrue(Frame(7, 2, on=True).matches(7, 2))
        self.assertFalse(Frame(7, 2, on=True).matches(7, 3))
        self.assertTrue(Frame(7, 0, group=True, on=False).matches(7, 3))
        self.assertFalse(Frame(8, 2, on=True).matches(7, 2))

    def test_press_filter(self):
        flt = protocol.PressFilter()
        frame = Frame(1, 0, on=True)
        results = [flt.is_new(frame, i * 0.08) for i in range(6)]
        self.assertEqual(results, [True, False, False, False, False, False])
        self.assertTrue(flt.is_new(frame, 2.0))

    def test_ids(self):
        self.assertEqual(protocol.parse_remote_id("0x1F"), 31)
        self.assertEqual(protocol.parse_remote_id(" 42 "), 42)
        with self.assertRaises(ValueError):
            protocol.parse_remote_id(str(1 << 26))
        self.assertNotIn(protocol.generate_remote_id({1, 2}), {1, 2})


if __name__ == "__main__":
    unittest.main()
