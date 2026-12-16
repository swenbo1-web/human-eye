"""Independent checks for decisions, zero motion and stored counterexamples."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import action
import question
import recheck
from integer_surface import GridCheck


class WorthAsking(unittest.TestCase):
    def test_opposite(self):
        # One enticing response cannot improve the limiting row.
        best, floor = (5., 5.), 1.
        offers = {"one": [(4., 1.), (1., 1.)], "shared": [(2., 1.), (2., 1.)]}
        d = question.decide(best, floor, offers, wrong_upper=.25)
        self.assertEqual(d["question"], "shared")
        self.assertEqual(d["margin_mm"], .75)
        self.assertFalse(d["can_write"])
        for p, cost in ((1., 0.), (.25, .75), (.5, .8)):
            d = question.decide(best, floor, offers, wrong_upper=p, cost=cost)
            self.assertIsNone(d["question"])

    def test_extreme_probabilities(self):
        cases = [(1.5, 2.), (3., 1.5), (3., 4.), (3., 1.)]
        for p in [0., .125, .25, .625, .875, 1.]:
            d = question.decide([4.]*len(cases), 1., {"candidate": cases}, wrong_upper=p)
            self.assertEqual(d["net_regret_mm"], max(4.-(a+v*(b-a)) for a, b in cases for v in (0., p)))
        self.assertIsNone(question.decide([1.], 0., {}, wrong_upper=0.)["question"])

    def test_missing_bounds(self):
        for row in ([], [(1., 0.)], [(1., float("nan"))], [(1., False)], [(5., 1.)]):
            with self.assertRaises(ValueError):
                question.decide([2.], 1., {"test": row}, wrong_upper=.25)


class Consequence(unittest.TestCase):
    def test_all_binary_orders(self):
        values = [b"common", b"second"]
        for a, b in product(values, repeat=2):
            for c, d in product(values, repeat=2):
                called = []
                def read(q):
                    called.append(q)
                    return (a, b) if q == "a" else (c, d)
                s = action.select("a", ["b"], b"common", read)
                self.assertFalse(s["authorization"] or s["trial"] or s["writes"])
                if a != b:
                    self.assertEqual((s["question"], called), ("a", ["a"]))
                elif a == b"second":
                    self.assertEqual((s["state"], called), ("unknown", ["a"]))
                elif c != d:
                    self.assertEqual((s["question"], called), ("b", ["a", "b"]))
                else:
                    self.assertEqual(s["state"], "abstain" if c == b"common" else "unknown")

    def test_do_not_guess(self):
        s = action.select(None, (), b"common", self.fail)
        self.assertEqual(s["state"], "abstain")
        for result in (None, (b"x",), (b"1", b"x"), (b"initial", b"initial")):
            s = action.select("a", ["b"], b"common", lambda q: result if q == "a" else self.fail())
            self.assertEqual(s["state"], "unknown")
        with self.assertRaises(ValueError):
            action.select("a", ["a"], b"common", self.fail)


class Consistency(unittest.TestCase):
    def test_adverse_field(self):
        g = GridCheck([(-1., 0.), (1., 0.), (0., 1.), (1., 1.)],
                      [(0, 1, 2), (2, 1, 3)], [True]*4,
                      [[.2, .3, -.5, .1], [-.1, .31, -.2, -.1]])
        b = [g.ticks(x) for x in (.2, .3, -.1, .0)]
        c = [g.ticks(x) for x in (.08, -.1, .04, .0)]
        def payoff(t):
            return recheck.metrics(g, t, b)[1]-recheck.metrics(g, t, c)[1]
        _, witness = recheck.rms_witness(g, b, c)
        full = max(payoff([x+s for x, s in zip(row, signs)]) for row in g.r
                   for signs in product([-g.e, g.e], repeat=4))
        self.assertEqual(payoff(witness), full)
        self.assertEqual(full, F(g.second(b, c), 12*g.total*g.unit**2))

    def test_narrow_break(self):
        data = json.loads(Path(__file__).with_name("witness.json").read_bytes())
        s = recheck.replay(data)
        self.assertEqual(s["failed_ranges"][0][:2], [949387664, 949467588])
        self.assertTrue(s["actual"][949387664]["nominal_worse"])
        self.assertFalse(s["actual"][949467589]["flags"])


if __name__ == "__main__":
    unittest.main()
