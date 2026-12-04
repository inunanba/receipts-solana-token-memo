import copy
import unittest

from receipts.evidence import EvidenceStore, canonical_sha256
from receipts.pipeline import analyze
from receipts.site import CASES, ROOT, build
from receipts.workbench import field_evidence, manifest, render


class Workbench(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / "fixtures" / "bonk"
        self.mint = (self.folder / "_mint.txt").read_text().strip()
        self.store = EvidenceStore.load(self.folder)

    def test_real_capture_and_missing_fixture(self):
        result = manifest(ROOT, CASES)
        bonk, _, _, new, _, demo = result["cases"]
        self.assertAlmostEqual(bonk["metrics"]["top_holder_pct"]["value"], 10.3951)
        self.assertEqual(bonk["metrics"]["market_cap"]["value"], 188544290.0)
        self.assertFalse(new["metrics"])
        self.assertFalse(demo["metrics"])
        self.assertTrue(demo["synthetic"])
        self.assertNotEqual(demo["mint"], result["demo"]["ref"]["mint"])

    def test_mutated_or_wrong_subject_is_unavailable(self):
        o = self.store.items["cg_coin"]
        o.body["name"] = "Modified"
        self.assertIsNone(field_evidence(analyze(self.mint, self.store), "market_cap"))
        o.sha256 = canonical_sha256(o.body)
        o.subject = "wrong"
        self.assertIsNone(field_evidence(analyze(self.mint, self.store), "market_cap"))

    def test_old_or_non_official_or_missing_metadata_excluded(self):
        for attr, val in (("url", "https://coingecko.com.example/report"),
                          ("fetched_at", "2025-12-01T12:00:00Z"),
                          ("subject", "")):
            with self.subTest(attr=attr):
                store = copy.deepcopy(self.store)
                setattr(store.items["cg_coin"], attr, val)
                self.assertIsNone(field_evidence(analyze(self.mint, store), "market_cap"))

    def test_generated_panel_has_replay_controls(self):
        panel = render(ROOT, CASES)
        self.assertIn("Local workbench", panel)
        self.assertIn("Reference Solana mint (supplied by you)", panel)
        self.assertIn("Never share secrets", panel)

    def test_hold_on_holder_disagreement(self):
        memo = analyze(self.mint, self.store)
        get = memo.resolver.try_value
        memo.resolver.try_value = lambda k: (False,None) if k == "x.top1_match" else get(k)
        self.assertIsNone(field_evidence(memo, "top_holder_pct"))


if __name__ == "__main__":
    unittest.main()
