import importlib.util
import pathlib
import random
import sys
import unittest

# Loaded by path so these run without OpenTimelineIO installed.
_path = pathlib.Path(__file__).parents[1] / "filmtool" / "nle_core.py"
_spec = importlib.util.spec_from_file_location("nle_core_standalone", _path)
c = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = c
_spec.loader.exec_module(c)

A = c.Item(20, 10, "a", (0, 100))
B = c.Item(30, 10, "b", (0, 100))
D = c.Item(20, 10, "d", (0, 100))
T = [A, B, D]


def shape(items):
    return [(i.ref, i.start, i.dur) for i in items]


def total(items):
    return sum(i.dur for i in items)


class Edits(unittest.TestCase):
    def test_roll(self):
        self.assertEqual(shape(c.roll(T, 0, 5))[:2], [("a", 10, 25), ("b", 15, 25)])

    def test_slip(self):
        self.assertEqual(shape(c.slip(T, 1, -10))[1], ("b", 0, 30))

    def test_slide(self):
        self.assertEqual(shape(c.slide(T, 1, 4)),
                         [("a", 10, 24), ("b", 10, 30), ("d", 14, 16)])

    def test_ripple_trim(self):
        self.assertEqual(total(c.ripple_trim(T, 0, "head", 5)), 65)
        self.assertEqual(total(c.ripple_trim(T, 0, "tail", 5)), 75)

    def test_insert_splits(self):
        new = c.Item(5, 0, "n")
        self.assertEqual(shape(c.insert(T, 8, new))[:3],
                         [("a", 10, 8), ("n", 0, 5), ("a", 18, 12)])

    def test_overwrite_keeps_downstream(self):
        out = c.overwrite(T, 15, c.Item(10, 0, "n"))
        self.assertEqual(shape(out), [("a", 10, 15), ("n", 0, 10),
                                      ("b", 15, 25), ("d", 10, 20)])

    def test_past_end_pads_gap(self):
        out = c.overwrite(T, 80, c.Item(5, 0, "n"))
        self.assertEqual(shape(out)[-2:], [(None, 0, 10), ("n", 0, 5)])

    def test_invalid_edits_rejected(self):
        before = shape(T)
        for op, args in [(c.roll, (0, 30)), (c.slip, (1, -11)), (c.slide, (0, 1)),
                         (c.slide, (1, 20)), (c.ripple_trim, (0, "tail", -20)),
                         (c.roll, (2, 1)), (c.slip, (0, 1.5))]:
            with self.subTest(op=op.__name__, args=args):
                self.assertRaises(c.EditError, op, T, *args)
        self.assertEqual(shape(T), before)

    def test_unknown_bounds_cannot_extend(self):
        self.assertRaises(c.EditError, c.ripple_trim, [c.Item(10, 0, "x")], 0, "tail", 1)

    def test_random_invariants(self):
        rng = random.Random(1)
        applied = 0
        for _ in range(5000):
            i, d = rng.randrange(3), rng.randint(-40, 40)
            op = rng.choice([c.roll, c.slip, c.slide])
            try:
                out = op(T, i, d)
            except c.EditError:
                continue
            applied += 1
            self.assertEqual(total(out), total(T))
            for item in out:
                self.assertTrue(item.dur > 0 and 0 <= item.start
                                and item.start + item.dur <= 100)
        self.assertGreater(applied, 500)


if __name__ == "__main__":
    unittest.main()
