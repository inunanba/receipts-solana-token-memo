"""Groundedness self-test. Runs offline on recorded cases; no key, no network.

For every case folder in fixtures/:
  1. the agent's own memo: every kept sentence must have all numbers/facts bound to evidence
     (a sentence whose source failed to load must be removed, never shipped);
  2. planted sentences (fixtures/<case>/_planted.json): fabrications must be removed,
     honest pinned sentences must be kept, plausible-but-unpinned ones must be held (never verified);
  3. tamper check: editing one stored response must make the claims that rely on it fail.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from .evidence import EvidenceStore
from .pipeline import analyze
from .verify import Claim, Verifier


def _planted(case: Path) -> list[dict]:
    p = case / "_planted.json"
    return json.loads(p.read_text())["claims"] if p.exists() else []


def run_case(case: Path) -> dict:
    store = EvidenceStore.load(case)
    mint = (case / "_mint.txt").read_text().strip() if (case / "_mint.txt").exists() else ""
    memo = analyze(mint, store)
    own_kept = memo.kept
    ungrounded = [r.claim.text for r in own_kept if r.claim.kind != "note" and not (r.bindings or r.claim.asserts)]
    out = {"case": case.name, "own_claims": len(memo.results), "own_kept": len(own_kept),
           "own_removed": len(memo.removed), "own_held": len(memo.held), "own_ungrounded_kept": ungrounded,
           "numbers_bound": sum(len(r.bindings) for r in own_kept)}

    v = Verifier(memo.resolver)
    planted = _planted(case)
    rows = []
    for p in planted:
        c = Claim(p["text"], p.get("cites", []), [tuple(a) for a in p.get("asserts", [])],
                  pins=[tuple(x) for x in p.get("pins", [])])
        res = v.check(c)
        rows.append({"text": p["text"], "expect": p["expect"], "got": res.status, "why": p.get("why", ""),
                     "reasons": [code for code, _ in res.reasons]})
    fab = [r for r in rows if r["expect"] == "REMOVED"]
    ctl = [r for r in rows if r["expect"] == "VERIFIED"]
    held = [r for r in rows if r["expect"] == "UNVERIFIED"]
    out["planted_caught"] = sum(r["got"] == "REMOVED" for r in fab)
    out["planted_total"] = len(fab)
    out["controls_kept"] = sum(r["got"] == "VERIFIED" for r in ctl)
    out["controls_total"] = len(ctl)
    out["held_ok"] = sum(r["got"] == "UNVERIFIED" for r in held)
    out["held_total"] = len(held)
    out["planted_rows"] = rows

    # tamper: change one number inside a stored body without updating its hash
    t = copy.deepcopy(store)
    target = next((e for e in ("gt_token", "gt_info", "cg_coin") if t.get(e) and t.get(e).status == "ok"), None)
    tampered_ok = None
    if target:
        body = t.get(target).body
        body["_tampered"] = True
        tm = analyze(mint, t)
        hit = [r for r in tm.results if target in {e for b in r.bindings for e in b.evidence}
               or any(code == "TAMPERED" for code, _ in r.reasons)]
        tampered_ok = bool(hit) and all(not r.verified for r in hit)
    out["tamper_detected"] = tampered_ok
    out["pass"] = (not ungrounded and out["planted_caught"] == out["planted_total"]
                   and out["controls_kept"] == out["controls_total"] and out["held_ok"] == out["held_total"]
                   and tampered_ok is not False)
    return out


def run(cases_dir: Path) -> int:
    cases = sorted(p for p in cases_dir.iterdir() if p.is_dir() and not p.name.startswith('_'))
    all_ok = True
    tot = {"kept": 0, "claims": 0, "caught": 0, "planted": 0, "ctl": 0, "ctl_total": 0, "held": 0, "held_total": 0}
    for case in cases:
        r = run_case(case)
        all_ok &= r["pass"]
        tot["kept"] += r["own_kept"]; tot["claims"] += r["own_claims"]
        tot["caught"] += r["planted_caught"]; tot["planted"] += r["planted_total"]
        tot["ctl"] += r["controls_kept"]; tot["ctl_total"] += r["controls_total"]
        tot["held"] += r["held_ok"]; tot["held_total"] += r["held_total"]
        print(f"[{'PASS' if r['pass'] else 'FAIL'}] {r['case']}: own memo {r['own_kept']}/{r['own_claims']} sentences kept, "
              f"{len(r['own_ungrounded_kept'])} kept without evidence, {r['numbers_bound']} numbers traced; "
              f"planted fabrications removed {r['planted_caught']}/{r['planted_total']}; "
              f"honest controls kept {r['controls_kept']}/{r['controls_total']}; unpinned-but-plausible held "
              f"{r['held_ok']}/{r['held_total']}; tamper detected: {r['tamper_detected']}")
        for row in r["planted_rows"]:
            if row["got"] != row["expect"]:
                print(f"    MISS: expected {row['expect']} got {row['got']}: {row['text']} {row['reasons']}")
    print(f"\nSUMMARY: kept sentences with evidence {tot['kept']}/{tot['kept']} · fabrications removed "
          f"{tot['caught']}/{tot['planted']} · honest controls kept {tot['ctl']}/{tot['ctl_total']} · "
          f"held {tot['held']}/{tot['held_total']} · "
          f"{'ALL PASS' if all_ok else 'FAILURES'}")
    return 0 if all_ok else 1
