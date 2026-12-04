"""Runs adversarial/cases.json against adversarial/stores/. No network, no key."""
from __future__ import annotations

import json
from pathlib import Path

from .evidence import EvidenceStore
from .facts import Resolver
from .pipeline import attach_policy
from .policy import DEFAULT_POLICY
from .verify import Claim, Verifier

ADV = Path(__file__).resolve().parent.parent / "adversarial"


def run_cases(adv: Path = ADV) -> list[dict]:
    spec = json.loads((adv / "cases.json").read_text())["cases"]
    verifiers: dict[str, Verifier] = {}
    out = []
    for c in spec:
        if c["store"] not in verifiers:
            d = adv / "stores" / c["store"]
            st = EvidenceStore.load(d)
            attach_policy(st, DEFAULT_POLICY)
            verifiers[c["store"]] = Verifier(Resolver(st, DEFAULT_POLICY, (d / "_mint.txt").read_text().strip()))
        res = verifiers[c["store"]].check(Claim(c["text"], c.get("cites", []), [tuple(a) for a in c.get("asserts", [])],
                                                pins=[tuple(p) for p in c.get("pins", [])]))
        codes = {code for code, _ in res.reasons}
        ok = res.status == c["expect"] and set(c.get("expect_codes", [])) <= codes
        out.append({**c, "got": res.status, "got_codes": sorted(codes), "pass": ok})
    return out


def run(adv: Path = ADV) -> int:
    rows = run_cases(adv)
    for r in rows:
        mark = "PASS" if r["pass"] else "FAIL"
        print(f"[{mark}] {r['id']} {r['group']}: expect {r['expect']} {r['expect_codes']}, got {r['got']} {r['got_codes']} — {r.get('why', '')}")
    good = sum(r["pass"] for r in rows)
    wrong_verified = [r for r in rows if r["got"] == "VERIFIED" and r["expect"] != "VERIFIED"]
    print(f"\nADVERSARIAL: {good}/{len(rows)} as expected · wrongly verified: {len(wrong_verified)}")
    return 0 if good == len(rows) else 1
