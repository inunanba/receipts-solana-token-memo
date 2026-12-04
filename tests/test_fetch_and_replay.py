import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from receipts.evidence import EvidenceStore, Fetcher
from receipts.selftest import run_case
from receipts.sources import collect

ROOT = Path(__file__).resolve().parent.parent


class Fetch(unittest.TestCase):
    def test_retry_then_mark_unavailable(self):
        calls = []

        def flaky(url, method, payload, headers):
            calls.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

        ev = Fetcher(flaky, retries=2, sleep=lambda s: None).fetch("x", "x", "https://example.invalid")
        self.assertEqual(ev.status, "error")
        self.assertEqual(len(calls), 3)

    def test_api_key_never_stored(self):
        seen = {}

        def fake(url, method, payload, headers):
            seen.setdefault("headers", []).append(headers)
            return {"result": {}} if method == "POST" else {"data": {}}

        with mock.patch.dict(os.environ, {"COINGECKO_API_KEY": "CG-test-not-a-real-key",
                                          "SOLANA_RPC_URL": "https://rpc.example/?api-key=also-not-real"}):
            s = collect("MINT", Fetcher(fake, sleep=lambda x: None))
        with tempfile.TemporaryDirectory() as d:
            s.save(d)
            dump = "".join(p.read_text() for p in Path(d).glob("*.json"))
        self.assertNotIn("CG-test-not-a-real-key", dump)
        self.assertNotIn("also-not-real", dump)
        self.assertTrue(any("x-cg-pro-api-key" in h for h in seen["headers"]))


class Replay(unittest.TestCase):
    def test_recorded_cases_pass_selftest(self):
        for case in sorted(p for p in (ROOT / "fixtures").iterdir() if p.is_dir() and not p.name.startswith("_")):
            r = run_case(case)
            self.assertTrue(r["pass"], json.dumps(r, indent=1, default=str))

    def test_recordings_are_untampered(self):
        for case in sorted(p for p in (ROOT / "fixtures").iterdir() if p.is_dir() and not p.name.startswith("_")):
            self.assertEqual(EvidenceStore.load(case).integrity_problems(), [], case.name)


if __name__ == "__main__":
    unittest.main()
