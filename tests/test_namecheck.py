import dataclasses
import json
import subprocess
import sys
import unittest
from pathlib import Path

from receipts.evidence import EvidenceStore, canonical_sha256
from receipts.namecheck import example_identities, matches, recorded_identity, valid_mint


class NameCheck(unittest.TestCase):
    def setUp(self):
        self.ref, self.same, self.variant = example_identities()
        self.folder = Path(__file__).resolve().parent.parent / "fixtures" / "bonk"
        self.mint = (self.folder / "_mint.txt").read_text().strip()

    def test_same_name_normalized_and_duplicate_address(self):
        self.assertEqual(matches(self.ref, [self.ref, self.same, self.same, self.variant]),
                         [("Same name", self.same), ("Similar name (spacing or formatting)", self.variant)])

    def test_ticker_only_and_no_match(self):
        other = dataclasses.replace(self.same, name="Other")
        self.assertEqual(matches(self.ref, [other])[0][0], "Same ticker symbol")
        self.assertEqual(matches(self.ref, [dataclasses.replace(other, symbol="OTHER")]), [])

    def test_mint_addresses_are_exact_distinct_and_32_bytes(self):
        self.assertTrue(valid_mint(self.ref.mint))
        self.assertNotEqual(self.ref.mint, self.same.mint)
        for val in ("O"*32, "1"*31, "1"*33, "z"*44, 7, None):
            self.assertFalse(valid_mint(val))
        self.assertEqual(matches(self.ref, [dataclasses.replace(self.same, mint="O"*32)]), [])

    def test_recorded_sources_have_matching_hash_subject_and_address(self):
        store = EvidenceStore.load(self.folder)
        self.assertEqual(recorded_identity(self.mint, store).mint, self.mint)
        self.assertIsNone(recorded_identity(self.ref.mint, store))
        store.items["cg_coin"].body["name"] = "Modified"
        store.items["gt_token"].subject = self.ref.mint
        self.assertIsNone(recorded_identity(self.mint, store))

    def test_hashed_record_of_other_mint_is_not_used(self):
        store = EvidenceStore.load(self.folder)
        a = store.items["cg_coin"]
        a.body["platforms"]["solana"] = self.same.mint
        a.sha256 = canonical_sha256(a.body)
        b = store.items["gt_token"]
        b.body["data"]["attributes"]["address"] = self.same.mint
        b.sha256 = canonical_sha256(b.body)
        self.assertIsNone(recorded_identity(self.mint, store))

    def test_two_same_mint_sources_disagree_on_identity(self):
        store = EvidenceStore.load(self.folder)
        a = store.items["cg_coin"]
        a.body["name"] = "Unrelated name"
        a.sha256 = canonical_sha256(a.body)
        self.assertIsNone(recorded_identity(self.mint, store))

    def test_cli_counts_missing_records_and_never_returns_safety_verdict(self):
        root = self.folder.parent
        proc = subprocess.run([sys.executable, "-m", "receipts", "namecheck",
                               str(self.folder), str(root / "pyusd"), str(root / "usdc")],
                              capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "NO_MATCH_IN_RECORDED_SET")
        self.assertEqual(out["reference_directories_unchecked"], 1)
        self.assertIsNone(out["safety_verdict"])


if __name__ == "__main__":
    unittest.main()
