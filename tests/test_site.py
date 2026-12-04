import re
import tempfile
import unittest
from pathlib import Path

from receipts.site import build


class Site(unittest.TestCase):
    def test_page_is_self_contained_and_keyless(self):
        with tempfile.TemporaryDirectory() as d:
            html = build(Path(d) / "index.html").read_text()
        self.assertNotRegex(html, r"https?://[^\s\"'<>]*\.(js|css|woff2?|png|jpg)\b")  # no external assets
        self.assertNotIn("<script src", html)
        self.assertNotIn("x-cg-pro-api-key", html.lower())
        self.assertNotRegex(html, r"CG-[A-Za-z0-9]{10,}")
        for tab in ("BONK", "PayPal USD", "USDC", "Brand-new token", "Transfer-fee token", "Try to fool it"):
            self.assertIn(tab, html)
        self.assertIn('href="https://www.coingecko.com/en/api/"', html)
        self.assertNotIn("rc.innerHTML", html)
        self.assertIn("Powered by <a", html)
        self.assertIn(">CoinGecko API</a>", html)
        self.assertNotIn(">Coingecko API</a>", html)
        self.assertIn("table .badge,table .code", html)
        self.assertIn("credit.cloneNode(true)", html)
        self.assertIn('href="https://www.geckoterminal.com/"', html)
        self.assertIn("Local policy rule", html)
        self.assertIn("overflow-wrap:anywhere", html)

    def test_page_shows_removed_and_held_not_only_good_news(self):
        with tempfile.TemporaryDirectory() as d:
            html = build(Path(d) / "index.html").read_text()
        self.assertIn("FIELD_MISMATCH", html)
        self.assertIn("AMBIGUOUS_SOURCE", html)
        self.assertRegex(html, r"wrongly verified")


if __name__ == "__main__":
    unittest.main()
