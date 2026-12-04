import unittest

from receipts import llm
from receipts.facts import Resolver
from receipts.policy import DEFAULT_POLICY
from receipts.verify import Claim, Verifier
from tests.helpers import MINT, store


class LLM(unittest.TestCase):
    def setUp(self):
        self.v = Verifier(Resolver(store(), DEFAULT_POLICY, MINT))
        self.c = Claim("Market cap is $9.80M.", pins=[("$9.80M", "cg.market_cap_usd")])

    def test_even_a_faithful_rewrite_does_not_contact_model(self):
        calls = []
        out = llm.polish(self.c, self.v, ask=lambda t: calls.append(t))
        self.assertIs(out, self.c)
        self.assertEqual(calls, [])

    def test_rewrite_that_changes_a_number_is_dropped(self):
        out = llm.polish(self.c, self.v, ask=lambda t: "Market cap is about $98M right now.")
        self.assertEqual(out.text, self.c.text)

    def test_llm_failure_falls_back(self):
        def boom(t):
            raise RuntimeError("no llm")
        self.assertEqual(llm.polish(self.c, self.v, ask=boom).text, self.c.text)

    def test_off_by_default(self):
        self.assertFalse(llm.enabled())


if __name__ == "__main__":
    unittest.main()
