"""Build a narrow manifest for the local replay workbench; no live operations."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .evidence import EvidenceStore, canonical_sha256
from .namecheck import example_identities, valid_mint
from .pipeline import analyze

KEYS = {
    "pool_age_days": ("x.top_pool_age_days", "days"),
    "top_holder_pct": ("cg.holders_top1_pct", "%"),
    "market_cap": ("cg.market_cap_usd", "USD"),
}


def _date(t):
    try:
        d = datetime.fromisoformat(t)
        return d if d.tzinfo and d.utcoffset() == timezone.utc.utcoffset(d) else None
    except (TypeError, ValueError):
        return None


def field_evidence(memo, key):
    """Admit only timestamped, hashed, same-mint records; hold disagreements."""
    if key not in KEYS or not valid_mint(memo.mint):
        return None
    r = memo.resolver
    fact, unit = KEYS[key]
    val, err = r.try_value(fact)
    evidences = r.evidence_of(fact)
    if (err or type(val) not in (int, float) or not math.isfinite(val)
            or val < 0 or (key == "top_holder_pct" and val > 100) or len(evidences) != 1):
        return None
    ev = memo.store.get(next(iter(evidences)))
    if not ev or ev.status != "ok" or ev.subject != memo.mint or r.subject_problem(ev.id):
        return None
    try:
        url = urlsplit(ev.url)
        if (url.scheme != "https" or url.hostname not in {
                "api.coingecko.com", "pro-api.coingecko.com", "api.geckoterminal.com"
        } or url.username or url.password or url.fragment or canonical_sha256(ev.body) != ev.sha256):
            return None
        when = _date(ev.fetched_at)
        latest = max((d for e in memo.store.items.values()
                      if e.id != "policy" and e.status == "ok" and e.subject == memo.mint
                      and (d := _date(e.fetched_at))), default=None)
        if not when or not latest or (latest-when).total_seconds() > 3600:
            return None
    except (TypeError, ValueError):
        return None
    if key == "top_holder_pct":
        comparison, _ = r.try_value("x.top1_match")
        if comparison is False:
            return None
    return dict(mint=memo.mint, value=val, unit=unit, source=ev.url,
                path=r.path_of(fact), at=when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                sha=ev.sha256)


def snapshot(folder: Path, label: str):
    mint = (folder / "_mint.txt").read_text().strip()
    m = analyze(mint, EvidenceStore.load(folder))
    name = m.resolver.try_value("cg.name")[0] or m.resolver.try_value("gt.name")[0] or label
    metrics = {k: e for k in KEYS if (e := field_evidence(m, k))}
    holds = sorted({code for res in [*m.held, *m.removed] for code, _ in res.reasons})
    return dict(label=label, name=str(name), mint=mint, metrics=metrics, holds=holds)


def manifest(root, cases):
    s = [snapshot(root / "fixtures" / folder, label) for folder, label, _ in cases]
    ref = example_identities()[0]
    offset = len(ref.mint) // 2
    other = ref.mint[:offset] + ("2" if ref.mint[offset] == "1" else "1") + ref.mint[offset+1:]
    assert valid_mint(other) and other != ref.mint
    demo = dict(label="Synthetic look-alike fixture", name=ref.name, mint=ref.mint, synthetic=True,
                metrics={}, holds=["No captured source data in this example."])
    return dict(cases=[*s, demo], demo={"ref": {"mint": other, "name": "Example D0llar"}})


def render(root, cases):
    data = json.dumps(manifest(root, cases), ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    return """<section class="case" id="c-workbench"><h2>Local workbench</h2>
    <p class="lead">Optional tools. These checks use recorded data and never call a service. Keep the main replay unchanged.</p>
    <div class="hero wb">
      <label for="wb-case">Recorded case</label><select id="wb-case"></select>
      <p>Selected Solana mint: <code id="wb-mint"></code></p>
    </div>
    <div class="hero wb"><h3>1–2. Compare addresses and highlight look-alikes</h3>
      <p>Paste a reference you obtained yourself. Receipts does not certify who issued it.</p>
      <label for="wb-ref">Reference Solana mint (supplied by you)</label>
      <input id="wb-ref" maxlength="44" spellcheck="false" autocomplete="off">
      <label for="wb-ref-name">Reference display name (optional)</label>
      <input id="wb-ref-name" maxlength="100" autocomplete="off">
      <button type="button" id="wb-compare">Compare addresses</button>
      <button type="button" id="wb-example">Try a synthetic example</button>
      <pre id="wb-match" aria-live="polite"></pre>
    </div>
    <div class="hero wb"><h3>3. Apply your own rules to this snapshot</h3>
      <p>Pass only means a condition matched this stored value. Missing evidence is held. Nothing here checks current conditions or recommends an action.</p>
      <label for="wb-age">Largest pool age at capture must be over (days)</label><input id="wb-age" inputmode="decimal" maxlength="17" value="7">
      <label for="wb-holder">Largest holder share must be under (%)</label><input id="wb-holder" inputmode="decimal" maxlength="17" value="15">
      <button type="button" id="wb-rules">Apply recorded-data checks</button><pre id="wb-policies" aria-live="polite"></pre>
    </div>
    <div class="hero wb"><h3>4. Copy a share card</h3>
      <p>Plain Markdown with timestamps and holds. This only copies locally; it never publishes.</p>
      <label for="wb-share-text">Unverified share card</label><textarea id="wb-share-text" readonly rows="4"></textarea>
      <button type="button" id="wb-copy-share">Copy share card</button><p id="wb-share-status" aria-live="polite"></p>
    </div>
    <div class="hero wb"><h3>5. Check a pasted AI response</h3>
      <p>Ask your AI to use this JSON shape and not guess missing fields. Never share secrets. Receipts won't contact any AI or follow pasted URLs. Only three listed fields can be compared: pool_age_days, top_holder_pct, market_cap. Numbers must match the stored value exactly. Even matching numbers do not verify the sentence.</p>
      <label for="wb-template">Copyable JSON template</label><textarea id="wb-template" readonly rows="4"></textarea>
      <button type="button" id="wb-copy-template">Copy JSON template</button><p id="wb-template-status" aria-live="polite"></p>
      <label for="wb-paste-input">Paste JSON (max. 8 rows / 6,000 characters)</label><textarea id="wb-paste-input" maxlength="6000" rows="4"></textarea>
      <button type="button" id="wb-verify-paste">Check pasted numbers</button><pre id="wb-paste-result" aria-live="polite"></pre>
    </div>
    <script type="application/json">""" + data + "</script></section>"
