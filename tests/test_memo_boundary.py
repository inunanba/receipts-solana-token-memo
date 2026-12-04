import json
import re
import tempfile
import unittest
from pathlib import Path

from receipts.pipeline import analyze
from receipts.report import to_json, to_markdown
from receipts.site import build
from receipts.verify import Claim
from tests.helpers import MINT, store


class MemoBoundary(unittest.TestCase):
    def test_aliases_and_a_claimed_template_origin_do_not_validate_a_sentence(self):
        lines = (
            "Market cap doubled to $9.80M.",
            "Market cap was $9.80M yesterday.",
            "Market cap excluding treasury holdings is $9.80M.",
            "At the opening bell, market cap was $9.80M.",
            "Market cap recovered to $9.80M.",
            "Market cap on circulating units alone is $9.80M.",
            "Market cap is $9.80M.",
        )
        claims = [Claim(s, pins=[("$9.80M", "cg.market_cap_usd")],
                        id=f"outside-{i}", origin="template") for i, s in enumerate(lines)]
        memo = analyze(MINT, store(), extra_claims=claims)
        payload = json.loads(to_json(memo))
        self.assertTrue(memo.kept)
        self.assertTrue(all(not r.claim.id.startswith("outside-") for r in memo.kept))
        self.assertTrue(any(any(b.fact == "cg.market_cap_usd" for b in r.bindings) for r in memo.kept))
        for row in [r for r in payload["claims"] if r["id"].startswith("outside-")]:
            self.assertEqual(row["status"], "UNVERIFIED")
            self.assertIn("FREE_TEXT_NOT_VERIFIED", [code for code, _ in row["reasons"]])
            self.assertEqual(row["bindings"][0]["fact"], "cg.market_cap_usd")
        markdown = to_markdown(memo)
        trusted, held = markdown.split("## Held", 1)
        self.assertNotIn("opening bell", trusted)
        self.assertIn("opening bell", held)
        self.assertIn("number sources only:", held)

    def test_wrong_number_is_removed_not_shown_as_a_supported_receipt(self):
        c = Claim("Market cap is $123.45M.", id="wrong", pins=[("$123.45M", "cg.market_cap_usd")],
                  origin="template")
        memo = analyze(MINT, store(), extra_claims=[c])
        wrong = next(r for r in memo.removed if r.claim.id == "wrong")
        self.assertEqual(wrong.bindings, [])

    def test_demo_page_renders_the_separate_statuses_and_receipts(self):
        with tempfile.TemporaryDirectory() as d:
            page = build(Path(d) / "index.html").read_text()
        demo = page.split("<h2>Correct number, added meaning</h2>", 1)[1].split("</ul>", 1)[0]
        rows = re.findall(r"<li[^>]*>.*?</li>", demo, re.S)
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum('class="badge VERIFIED"' in row for row in rows), 1)
        self.assertEqual(sum('class="badge UNVERIFIED"' in row for row in rows), 7)
        self.assertTrue(all('class="n" data-r=' in row for row in rows))
        self.assertIn('href="https://www.coingecko.com/en/api/"', demo)
