"""CLI.

  python -m receipts memo <MINT>                 live, keyless (public endpoints)
  python -m receipts memo <MINT> --replay DIR    replay recorded evidence (no network)
  python -m receipts record <MINT> DIR           record evidence for replay
  python -m receipts namecheck REPLAY REFERENCE...  compare token identities in saved directories only
  python -m receipts selftest                    groundedness self-test on the recorded cases
  python -m receipts adversarial                 fixed look-alike cases (same value, other field; unit; stale; one side)
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

from .evidence import EvidenceStore
from .namecheck import matches, recorded_identity
from .pipeline import analyze, attach_policy
from .policy import DEFAULT_POLICY
from .report import to_json, to_markdown
from .sources import collect

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="receipts")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("memo")
    m.add_argument("mint", nargs="?", default="")
    m.add_argument("--replay")
    m.add_argument("--json", action="store_true")
    rec = sub.add_parser("record")
    rec.add_argument("mint")
    rec.add_argument("dir")
    st = sub.add_parser("selftest")
    st.add_argument("--cases", default=str(ROOT / "fixtures"))
    sub.add_parser("adversarial")
    sub.add_parser("site")
    nc = sub.add_parser("namecheck", help="compare saved Solana identities; no network")
    nc.add_argument("replay")
    nc.add_argument("references", nargs="+")
    a = ap.parse_args(argv)

    if a.cmd == "memo":
        mint = a.mint
        if a.replay:
            store = EvidenceStore.load(a.replay)
            mf = Path(a.replay) / "_mint.txt"
            if mf.exists():
                mint = mf.read_text().strip()
        else:
            store = collect(mint)
        memo = analyze(mint, store)
        sys.stdout.write(to_json(memo) if a.json else to_markdown(memo))
        return 0
    if a.cmd == "record":
        from .evidence import Fetcher
        store = collect(a.mint, Fetcher(retries=2, backoff=2.0))
        attach_policy(store, DEFAULT_POLICY)
        store.save(a.dir)
        (Path(a.dir) / "_mint.txt").write_text(a.mint + "\n")
        bad = [e.id for e in store.items.values() if e.status != "ok"]
        print(f"recorded {len(store.items)} responses to {a.dir}" + (f" (errors: {', '.join(bad)})" if bad else ""))
        return 0
    if a.cmd == "selftest":
        from .selftest import run
        return run(Path(a.cases))
    if a.cmd == "site":
        from .site import build
        print(build())
        return 0
    if a.cmd == "namecheck":
        def identity(folder):
            p = Path(folder)
            return recorded_identity((p / "_mint.txt").read_text().strip(), EvidenceStore.load(p))

        try:
            selected = identity(a.replay)
            candidates = [identity(p) for p in a.references]
        except (ValueError, OSError, TypeError):
            print("Could not read a recorded identity directory.", file=sys.stderr)
            return 2
        hits = matches(selected, [r for r in candidates if r]) if selected else []
        print(json.dumps({
            "coverage": "recorded directories only; no live search",
            "selected": dataclasses.asdict(selected) if selected else None,
            "reference_directories_checked": sum(r is not None for r in candidates),
            "reference_directories_unchecked": sum(r is None for r in candidates),
            "status": ("UNKNOWN" if not selected or not any(candidates) else
                       "LOOK_ALIKE_WARNING" if hits else "NO_MATCH_IN_RECORDED_SET"),
            "matches": [{"reason": why, **dataclasses.asdict(r)} for why, r in hits],
            "safety_verdict": None,
        }, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "adversarial":
        from .adversarial import run
        return run()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
