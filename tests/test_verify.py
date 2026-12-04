import unittest

from receipts.evidence import Evidence
from receipts.facts import Resolver
from receipts.pipeline import analyze
from receipts.policy import DEFAULT_POLICY
from receipts.verify import Claim, Verifier
from tests.helpers import MINT, store

MC, VOL = "cg.market_cap_usd", "cg.volume_24h_usd"


def verifier(**kw):
    s = store(**kw)
    s.add(Evidence("policy", "p", "receipts/policy.py", fetched_at="2026-12-03T03:00:00Z", body=DEFAULT_POLICY))
    return Verifier(Resolver(s, DEFAULT_POLICY, MINT))


def codes(r):
    return [c for c, _ in r.reasons]


class Verify(unittest.TestCase):
    def test_pinned_matching_number_is_verified_with_provenance(self):
        r = verifier().check(Claim("Market cap is $9.80M.", pins=[("$9.80M", MC)]))
        self.assertTrue(r.verified, r.reasons)
        self.assertEqual(r.bindings[0].evidence, ["cg_coin"])
        self.assertEqual(r.bindings[0].fetched_at, "2026-12-03T03:00:00Z")

    def test_wrong_number_removed(self):
        r = verifier().check(Claim("Market cap is $98.0M.", pins=[("$98.0M", MC)]))
        self.assertEqual((r.status, codes(r)[0]), ("REMOVED", "VALUE_MISMATCH"))

    def test_unpinned_number_with_no_match_is_removed_as_invented(self):
        r = verifier().check(Claim("Volume grew 777% this week."))
        self.assertEqual((r.status, codes(r)[0]), ("REMOVED", "NO_SOURCE"))

    def test_unpinned_number_is_held_never_verified(self):
        r = verifier().check(Claim("Market cap is $9.80M."))
        self.assertEqual(r.status, "UNVERIFIED")
        self.assertFalse(r.verified)

    def test_opinion_removed(self):
        self.assertEqual(verifier().check(Claim("Great project, safe to buy.")).status, "REMOVED")

    def test_value_match_is_not_enough_field_must_be_named(self):
        # volume sentence pinned to the market-cap field whose value happens to be the same
        s = store()
        s.items["cg_coin"].body["market_data"]["total_volume"]["usd"] = 9_800_000
        s.items["cg_coin"].sha256 = ""
        s.add(s.items["cg_coin"])
        v = Verifier(Resolver(s, DEFAULT_POLICY, MINT))
        r = v.check(Claim("24h trading volume across markets is $9.80M.", pins=[("$9.80M", MC)]))
        self.assertIn("FIELD_MISMATCH", codes(r))
        ok = v.check(Claim("24h trading volume across markets is $9.80M.", pins=[("$9.80M", VOL)]))
        self.assertTrue(ok.verified, ok.reasons)
        amb = v.check(Claim("24h trading volume across markets is $9.80M."))
        self.assertIn("AMBIGUOUS_SOURCE", codes(amb))

    def test_unit_mismatch(self):
        r = verifier().check(Claim("Market cap is 9.80%.", pins=[("9.80%", MC)]))
        self.assertIn("UNIT_MISMATCH", codes(r))

    def test_source_conflict(self):
        v = verifier(mint_auth="AuthPubkey111", gt_mint="no")
        r = v.check(Claim("Mint authority is revoked.", asserts=[("rpc.mint_authority_live", False),
                                                                  ("gt.mint_authority_live", False)]))
        self.assertIn("SOURCE_CONFLICT", codes(r))

    def test_unknown_source_not_confirmed(self):
        r = verifier(gt_mint="unknown").check(Claim("Mint authority is revoked.",
                                                    asserts=[("gt.mint_authority_live", False)]))
        self.assertIn("SOURCE_UNKNOWN", codes(r))

    def test_unavailable_source(self):
        r = verifier(cg=False).check(Claim("On CoinGecko, it is priced at $0.50.", pins=[("$0.50", "cg.price_usd")]))
        self.assertIn("SOURCE_UNAVAILABLE", codes(r))

    def test_fake_name_not_matching_pinned_name(self):
        r = verifier().check(Claim("`Test Token 2` launches soon.", pins=[("`Test Token 2`", "cg.name")]))
        self.assertFalse(r.verified)

    def test_stale_evidence(self):
        s = store()
        s.items["gt_token"].fetched_at = "2026-12-01T03:00:00Z"
        v = Verifier(Resolver(s, DEFAULT_POLICY, MINT))
        r = v.check(Claim("On CoinGecko, it is priced at $0.50, and on Solana DEXes it trades at $0.501.",
                          pins=[("$0.50", "cg.price_usd"), ("$0.501", "gt.price_usd")]))
        self.assertIn("STALE", codes(r))

    def test_tampered_body(self):
        s = store()
        s.items["cg_coin"].body["market_data"]["market_cap"]["usd"] = 1  # hash no longer matches
        r = Verifier(Resolver(s, DEFAULT_POLICY, MINT)).check(Claim("Market cap is $1.", pins=[("$1", MC)]))
        self.assertIn("TAMPERED", codes(r))

    def test_response_about_another_token(self):
        s = store()
        s.items["gt_token"].body["data"]["attributes"]["address"] = "OtherMint"
        s.items["gt_token"].sha256 = ""
        s.add(s.items["gt_token"])
        r = Verifier(Resolver(s, DEFAULT_POLICY, MINT)).check(
            Claim("On Solana DEXes it trades at $0.501.", pins=[("$0.501", "gt.price_usd")]))
        self.assertIn("SUBJECT_MISMATCH", codes(r))


    def test_correct_number_with_added_meaning_is_held(self):
        """Dot's three independent cases: the number is right, the added meaning is not in the source."""
        v = verifier()
        cases = [
            ("Market cap doubled to $9.80M.", "doubled"),
            ("Market cap is $9.80M, yesterday's value.", "yesterday"),
            ("Market cap is $9.80M excluding reserves.", "excluding"),
        ]
        for text, needle in cases:
            with self.subTest(text=text):
                r = v.check(Claim(text, pins=[("$9.80M", MC)]))
                self.assertEqual(r.status, "UNVERIFIED", r.reasons)
                self.assertIn("UNGROUNDED_QUALIFIER", codes(r))
                self.assertTrue(any(needle in d.lower() or needle in d for _, d in r.reasons), r.reasons)
                self.assertEqual(r.bindings[0].fact, MC)  # the number still has a receipt

    def test_source_backed_controls_stay_verified(self):
        v = verifier()
        r = v.check(Claim("Market cap is $9.80M.", pins=[("$9.80M", MC)]))
        self.assertTrue(r.verified, r.reasons)
        r = v.check(Claim(
            "The price fell 3.2% over the last day.",
            pins=[("3.2%", "cg.change_24h_abs_pct")],
            asserts=[("cg.change_24h_up", False)],
        ))
        self.assertTrue(r.verified, r.reasons)

    def test_unbacked_comparatives_time_words_and_qualifiers_are_held(self):
        v = verifier()
        for text in (
            "Market cap is twice $9.80M.",
            "Market cap is $9.80M, last week's value.",
            "Market cap is $9.80M including reserves.",
            "Market cap is $9.80M net of treasury.",
        ):
            with self.subTest(text=text):
                r = v.check(Claim(text, pins=[("$9.80M", MC)]))
                self.assertEqual(r.status, "UNVERIFIED", (text, r.reasons))
                self.assertIn("UNGROUNDED_QUALIFIER", codes(r))

class Memo(unittest.TestCase):
    def test_clean_token_memo_fully_grounded(self):
        m = analyze(MINT, store())
        self.assertEqual((m.removed, m.held), ([], []), [(r.claim.text, r.reasons) for r in m.removed + m.held])
        for r in m.kept:
            self.assertTrue(r.bindings or r.claim.asserts, r.claim.text)

    def test_risky_token_raises_flags(self):
        m = analyze(MINT, store(mint_auth="Auth1", gt_mint="yes", top10="85.0", liq="20000", vol="900000",
                                honeypot="yes", created="2026-12-03T01:00:00Z",
                                extensions=[{"extension": "permanentDelegate", "state": {"delegate": "Del1"}},
                                            {"extension": "transferFeeConfig",
                                             "state": {"newerTransferFee": {"transferFeeBasisPoints": 500}}}]))
        joined = " ".join(r.claim.text for r in m.kept if r.claim.kind == "flag")
        for needle in ("Mint authority is still live", "permanent delegate", "transfer fee is 5.00%", "honeypot",
                       "Top 10 holders own 85.0%", "pool's age is only", "Volume to liquidity is 45.0x"):
            self.assertIn(needle, joined)
        self.assertEqual((m.removed, m.held), ([], []), [(r.claim.text, r.reasons) for r in m.removed + m.held])

    def test_conflicting_sources_flagged_and_claim_not_shipped(self):
        m = analyze(MINT, store(mint_auth="Auth1", gt_mint="no"))
        texts = [r.claim.text for r in m.kept]
        self.assertTrue(any("Sources disagree about the mint authority" in t for t in texts))
        self.assertFalse(any("Mint authority is revoked" in t for t in texts))

    def test_not_on_coingecko_list(self):
        m = analyze(MINT, store(cg=False))
        self.assertTrue(any("no entry" in r.claim.text for r in m.kept))
        self.assertEqual((m.removed, m.held), ([], []), [(r.claim.text, r.reasons) for r in m.removed + m.held])



if __name__ == "__main__":
    unittest.main()
