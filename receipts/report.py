"""Render the memo. Every kept number links to the evidence it came from."""
from __future__ import annotations

import json

from .pipeline import Memo
from .verify import REASONS

_SEV = {"HIGH": "🚩 HIGH", "MEDIUM": "⚠️ MEDIUM", "INFO": "ℹ️ INFO"}


def to_markdown(m: Memo) -> str:
    c = m.counts()
    ev_ids = list(m.store.items)
    ref = {e: i + 1 for i, e in enumerate(ev_ids)}
    name = m.resolver.try_value("cg.name")[0] or m.resolver.try_value("gt.name")[0] or "Unknown token"
    out = [
        f"# Receipts: pre-buy memo for {name}",
        "",
        f"Mint: `{m.mint}`",
        "",
        f"**Receipts check: {c['verified']} verified · {c['removed']} removed "
        f"({c['not_checkable']} could not be checked) · {c['held']} held · {c['numbers_bound']} numbers pinned to a field and traced to data**",
        f"Red flags: {c['flags_high']} high · {c['flags_medium']} medium",
        "Powered by [Coingecko API](https://www.coingecko.com/en/api/). On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com/) and Solana JSON-RPC.",
        "",
        "> Read-only research. Receipts never trades, signs or connects a wallet. Not financial advice.",
        "",
    ]
    flags = [r for r in m.kept if r.claim.kind == "flag"]
    facts = [r for r in m.kept if r.claim.kind != "flag"]

    def line(r):
        refs = sorted({ref[e] for b in r.bindings for e in b.evidence} |
                      {ref[e] for k, _ in r.claim.asserts for e in m.resolver.evidence_of(k) if e in ref})
        tag = " ".join(f"[E{i}]" for i in refs)
        sev = f"{_SEV.get(r.claim.severity, '')} " if r.claim.kind == "flag" else ""
        return f"- {sev}{r.claim.text} {tag}".rstrip()

    if flags:
        out += ["## Red flags", ""] + [line(r) for r in flags] + [""]
    out += ["## What the data says", ""] + [line(r) for r in facts] + [""]
    if m.removed:
        out += ["## Removed by the verifier", ""]
        for r in m.removed:
            why = "; ".join(f"{code} ({REASONS.get(code, code)}): {d}" for code, d in r.reasons)
            out.append(f"- ~~{r.claim.text}~~  \n  reason: {why}")
        out.append("")
    if m.held:
        out += ["## Held (not shown as verified)", ""]
        for r in m.held:
            why = "; ".join(f"{code} ({REASONS.get(code, code)}): {d}" for code, d in r.reasons)
            import html
            # Keep held external content on one inert line. References are built separately.
            safe = html.escape(" ".join(r.claim.text.split()))
            for marker in ("[", "]", "`", "*", "_", "~", "|"):
                safe = safe.replace(marker, "\\" + marker)
            refs = sorted({ref[e] for b in r.bindings for e in b.evidence})
            numbers = " ".join(f"[E{i}]" for i in refs)
            out.append(f"- {safe}  \n  reason: {why}"
                       + (f"  \n  number sources only: {numbers}" if numbers else ""))
        out.append("")
    out += ["## Receipts (sources)", "", "| Ref | Source | Call | Fetched (UTC) | sha256 |", "|---|---|---|---|---|"]
    for e in ev_ids:
        ev = m.store.items[e]
        call = ev.url if ev.method == "GET" else f"POST {ev.url} `{(ev.request or {}).get('method', '')}`"
        h = ev.sha256[:12] if ev.status == "ok" else f"error: {ev.error[:60]}"
        when = ("Local policy rule; not fetched live" if e == "policy"
                else (ev.fetched_at or "Fetch time not recorded"))
        out.append(f"| E{ref[e]} | {ev.label} | {call} | {when} | {h} |")
    return "\n".join(out) + "\n"


def to_json(m: Memo) -> str:
    def res(r):
        return {
            "id": r.claim.id, "text": r.claim.text, "kind": r.claim.kind, "severity": r.claim.severity,
            "status": r.status, "reasons": r.reasons,
            "bindings": [{"number": b.number, "fact": b.fact, "value": b.value, "evidence": b.evidence,
                          "fetched_at": b.fetched_at, "path": m.resolver.path_of(b.fact)} for b in r.bindings],
            "asserts": [{"fact": k, "claimed": e, "actual": m.resolver.try_value(k)[0]} for k, e in r.claim.asserts],
        }
    return json.dumps({
        "mint": m.mint, "counts": m.counts(), "claims": [res(r) for r in m.results],
        "evidence": [{k: getattr(ev, k) for k in ("id", "label", "url", "method", "fetched_at", "status", "sha256", "error")}
                     for ev in m.store.items.values()],
        "attribution": "Powered by CoinGecko API",
        "onchain_attribution": "On-chain data provided by GeckoTerminal",
        "onchain_attribution_url": "https://www.geckoterminal.com/",
        "attribution_url": "https://www.coingecko.com/en/api/",
    }, indent=1, ensure_ascii=False, default=str)
