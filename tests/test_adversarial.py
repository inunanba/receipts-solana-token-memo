import unittest
from unittest import mock

from receipts import verify
from receipts.adversarial import run_cases


class Adversarial(unittest.TestCase):
    def test_fixed_cases(self):
        rows = run_cases()
        self.assertGreaterEqual(len(rows), 37)
        bad = [(r["id"], r["expect"], r["got"], r["got_codes"]) for r in rows if not r["pass"]]
        self.assertEqual(bad, [])

    def test_nothing_unexpected_is_ever_verified(self):
        for r in run_cases():
            if r["expect"] != "VERIFIED":
                self.assertNotEqual(r["got"], "VERIFIED", r["id"])

    def test_cases_cover_the_four_failure_families(self):
        groups = {r["group"] for r in run_cases()}
        for needle in ("same value, different field", "unit mismatch", "stale timestamp", "source on one side only", "added meaning"):
            self.assertIn(needle, groups)

    def test_the_old_value_only_matching_would_have_been_caught_by_these_cases(self):
        """Mutation check: switch the field-name check off and the same-value cases must start failing."""
        with mock.patch.object(verify, "terms_for", lambda key: ()):
            rows = run_cases()
        failed = {r["id"] for r in rows if not r["pass"]}
        self.assertTrue({"A02", "A03", "A04"} <= failed, failed)


if __name__ == "__main__":
    unittest.main()
