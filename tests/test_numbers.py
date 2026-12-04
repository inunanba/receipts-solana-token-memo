import unittest

from receipts.numbers import find_numbers, fmt_usd


class Numbers(unittest.TestCase):
    def test_units_and_precision(self):
        n = {x.text: x for x in find_numbers("Cap $187.27M, share 40.6%, ratio 4.5x, holders 1,021,313.")}
        self.assertAlmostEqual(n["$187.27M"].value, 187_270_000)
        self.assertAlmostEqual(n["$187.27M"].tol, 5_000)
        self.assertEqual(n["40.6%"].kind, "pct")
        self.assertEqual(n["4.5x"].kind, "ratio")
        self.assertEqual(n["1,021,313"].value, 1021313)

    def test_labels_are_not_claims(self):
        self.assertEqual(find_numbers("the top 10 holders, the 10 largest accounts, on 2026-05-01, mint DezX2b"), [])

    def test_tiny_price_format_roundtrip(self):
        s = fmt_usd(0.000002119559)
        (n,) = find_numbers(s)
        self.assertTrue(n.matches(0.000002119559))
        self.assertFalse(n.matches(0.0000025))


if __name__ == "__main__":
    unittest.main()
