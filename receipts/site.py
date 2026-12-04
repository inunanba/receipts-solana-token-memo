"""Builds a single static HTML page that replays recorded memos. No key, no network, no external files.

    python3 -m receipts site            # writes site/index.html
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .adversarial import run_cases
from .evidence import EvidenceStore
from .pipeline import analyze
from .namecheck import example_identities, matches, recorded_identity
from .selftest import run_case
from .verify import REASONS
from .workbench import render as render_workbench

ROOT = Path(__file__).resolve().parent.parent
CASES = [  # (folder, tab label, one line for a person who knows nothing)
    ("bonk", "BONK", "A big, well-known token. Mint and freeze rights are gone, but a few wallets hold a lot."),
    ("pyusd", "PayPal USD", "A real stablecoin whose issuer keeps control. Receipts flags what you give up by holding it."),
    ("usdc", "USDC", "Another stablecoin: control rights are live on purpose. Compare it with BONK."),
    ("new-launch", "Brand-new token", "A token minutes old that CoinGecko has not listed yet. Receipts says what it cannot check."),
    ("contra", "Transfer-fee token", "A Token-2022 mint with a 3% fee on every transfer, read from the mint itself. Not on CoinGecko's coin list."),
]
E = html.escape

LOGO = """<svg viewBox="0 0 64 72" width="56" height="63" aria-label="Receipts logo: a smiling receipt with a magnifying glass">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9945FF"/><stop offset="1" stop-color="#14F195"/></linearGradient></defs>
<path d="M8 4h40a4 4 0 0 1 4 4v54l-5-4-5 4-5-4-5 4-5-4-5 4-5-4-5 4V8a4 4 0 0 1 4-4z" fill="#fff" stroke="url(#g)" stroke-width="3"/>
<circle cx="22" cy="24" r="2.6" fill="#2b2b3a"/><circle cx="38" cy="24" r="2.6" fill="#2b2b3a"/>
<ellipse cx="16" cy="31" rx="4" ry="2.6" fill="#ffb3c7"/><ellipse cx="44" cy="31" rx="4" ry="2.6" fill="#ffb3c7"/>
<path d="M24 31q6 6 12 0" fill="none" stroke="#2b2b3a" stroke-width="2.4" stroke-linecap="round"/>
<path d="M15 44h30M15 50h20" stroke="#cfd3e6" stroke-width="2.4" stroke-linecap="round"/>
<circle cx="47" cy="47" r="9" fill="#fff" fill-opacity=".85" stroke="#2b2b3a" stroke-width="2.6"/>
<path d="M43 47l3 3 5-6" fill="none" stroke="#14c47b" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M54 54l7 8" stroke="#2b2b3a" stroke-width="3.4" stroke-linecap="round"/></svg>"""

CSS = """
:root{--ink:#1f2233;--mute:#667;--line:#e4e7f2;--bg:#f6f7fb;--ok:#0e9f6e;--bad:#d92d4f;--hold:#b7791f;--info:#4a63e7;--p:#9945FF}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--bg)}
header{display:flex;gap:14px;align-items:center;padding:14px 22px;background:#fff;border-bottom:3px solid transparent;border-image:linear-gradient(90deg,#9945FF,#14F195) 1}
header h1{margin:0;font-size:22px}header p{margin:0;color:var(--mute);font-size:13px}
nav{display:flex;gap:6px;flex-wrap:wrap;padding:10px 22px;background:#fff;border-bottom:1px solid var(--line)}
nav button{border:1px solid var(--line);background:#fff;padding:7px 14px;border-radius:999px;font:inherit;cursor:pointer;color:var(--ink)}
nav button[aria-selected=true]{background:var(--ink);color:#fff;border-color:var(--ink)}
main{max-width:1040px;margin:0 auto;padding:16px 22px 120px}
section.case{display:none}section.case.on{display:block}
.lead{color:var(--mute);margin:2px 0 12px;overflow-wrap:anywhere}
.score{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0 14px}
.pill{background:#fff;border:1px solid var(--line);border-radius:12px;padding:8px 14px;min-width:120px}
.pill b{display:block;font-size:24px;line-height:1.1}.pill span{font-size:12px;color:var(--mute)}
.pill.ok b{color:var(--ok)}.pill.bad b{color:var(--bad)}.pill.hold b{color:var(--hold)}
h2{font-size:14px;letter-spacing:.04em;text-transform:uppercase;color:var(--mute);margin:16px 0 6px}
ul.cl{list-style:none;margin:0;padding:0}ul.cl li{background:#fff;border:1px solid var(--line);border-left:4px solid var(--ok);border-radius:8px;padding:7px 11px;margin:5px 0}
ul.cl li.HIGH{border-left-color:var(--bad)}ul.cl li.MEDIUM{border-left-color:#f08c00}ul.cl li.INFO{border-left-color:var(--info)}
li.removed{border-left-color:var(--bad)!important;background:#fff5f6}li.removed .t{text-decoration:line-through;color:#8a8a99}
li.held{border-left-color:var(--hold)!important;background:#fffaf0}
.why{font-size:12.5px;color:#7a4b00}li.removed .why{color:#9a1b36}.code{font:600 11px ui-monospace,monospace;background:#eef0fb;border-radius:5px;padding:1px 5px;margin-right:4px;white-space:nowrap;word-break:normal;display:inline-block}
.sev{font-size:11px;font-weight:700;border-radius:5px;padding:1px 6px;margin-right:6px;color:#fff}.sev.HIGH{background:var(--bad)}.sev.MEDIUM{background:#f08c00}.sev.INFO{background:var(--info)}
button.n{font:inherit;border:0;border-bottom:2px dotted var(--p);background:#f4ecff;color:#4b1fa3;padding:0 3px;border-radius:3px;cursor:pointer}
button.n:hover,button.n.sel{background:#e3ccff}
#rc{position:fixed;left:0;right:0;bottom:0;background:#14172b;color:#e9ebff;padding:12px 22px;font-size:13px;display:none;border-top:3px solid #14F195;max-height:46vh;max-height:46dvh;overflow-y:auto;overflow-x:hidden;overflow-wrap:anywhere;white-space:normal;min-width:0;max-width:100%}
#rc.on{display:block}#rc code{color:#9be8c8;overflow-wrap:anywhere;word-break:break-word;white-space:normal}#rc b{color:#fff}#rc a{color:#9be8c8}#rc .source-credit{display:block;margin-top:3px;font-size:11px}
table{border-collapse:collapse;width:100%;table-layout:fixed;font-size:12.5px;background:#fff}td,th{border:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere;word-break:break-word}
details{margin-top:12px}summary{cursor:pointer;color:var(--mute)}
.badge{font-weight:700;font-size:11px;border-radius:5px;padding:2px 7px;color:#fff;white-space:nowrap}@media (max-width:480px){
  table td,table th{padding:4px 3px;font-size:11px;min-width:0}
  table .badge,table .code{display:inline-block;max-width:100%;white-space:normal;overflow-wrap:anywhere;word-break:break-word}
  table .code{padding:1px 3px;margin-right:0}
  table .badge{padding:2px 3px}
}
.badge.VERIFIED{background:var(--ok)}.badge.REMOVED{background:var(--bad)}.badge.UNVERIFIED{background:var(--hold)}
.identity{border-left:4px solid #dc8f22;overflow-wrap:anywhere}.identity h3{margin:0 0 3px;font-size:17px}.identity p{margin:5px 0}.identity code{overflow-wrap:anywhere}.identity li{margin:6px 0}
.hero{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:8px 0 14px}
.wb h3{margin:0 0 6px}.wb label{display:block;font-weight:600;margin-top:7px}.wb input,.wb select,.wb textarea{display:block;width:100%;min-width:0;font:inherit;padding:5px;margin-bottom:8px;border:1px solid #8b8fa0;border-radius:5px}.wb button{font:inherit;margin:3px 3px 3px 0;padding:5px 9px}.wb pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;font:inherit}.wb code{overflow-wrap:anywhere}footer{color:var(--mute);font-size:12px;padding:0 22px 20px;max-width:1040px;margin:0 auto}
"""

JS = """
const tabs=[...document.querySelectorAll('nav button')],secs=[...document.querySelectorAll('section.case')],rc=document.getElementById('rc');
function show(id){secs.forEach(s=>s.classList.toggle('on',s.id===id));tabs.forEach(b=>b.setAttribute('aria-selected',b.dataset.t===id));rc.classList.remove('on');history.replaceState(null,'','#'+id.slice(2))}
tabs.forEach(b=>b.onclick=()=>show(b.dataset.t));show(location.hash?'c-'+location.hash.slice(1):tabs[0].dataset.t);
document.addEventListener('click',e=>{const n=e.target.closest('button.n');if(!n)return;document.querySelectorAll('button.n.sel').forEach(x=>x.classList.remove('sel'));n.classList.add('sel');
const d=JSON.parse(n.dataset.r);
rc.replaceChildren();
const val=(tag,v)=>{const el=document.createElement(tag);el.textContent=String(v ?? '');return el};
rc.append(val('b','Receipt for '+d.number),' · field: ',val('b',d.field),' · stored value: ',val('code',d.value),
 document.createElement('br'),'source: ',val('code',d.url),
 document.createElement('br'),d.policy ? 'rule path: ' : 'path in response: ',val('code',d.path));
if(d.policy) rc.append(document.createElement('br'),'Local policy rule · not fetched live');
else if(d.at) rc.append(document.createElement('br'),'fetched: ',String(d.at),' (UTC)');
else rc.append(document.createElement('br'),'Fetch time not recorded');
if(d.mint) rc.append(document.createElement('br'),'Memo mint (Solana): ',val('code',d.mint));
if(d.sha) rc.append(' · sha256: ',val('code',d.sha));
const credit=n.closest('section')?.querySelector('.source-credit');
if(!d.policy&&credit) rc.append(document.createElement('br'),credit.cloneNode(true));
rc.classList.add('on')});
"""


def _reason_html(reasons) -> str:
    return " ".join(f'<span class="code">{E(c)}</span>' for c, _ in reasons) + "<br>" + E(
        "; ".join(f"{REASONS.get(c, c)}: {d}" if d else REASONS.get(c, c) for c, d in reasons))


def _sentence(m, r) -> str:
    raw = r.claim.text
    out, pos = [], 0
    for b in sorted(r.bindings, key=lambda b: raw.find(b.number, 0)):
        i = raw.find(b.number, pos)
        if i < 0:
            continue
        info = m.store.items[b.evidence[0]] if b.evidence else None
        val = b.value if not isinstance(b.value, float) else float(f"{b.value:.10g}")
        rec = {"number": b.number.strip("`"), "field": m.resolver.label(b.fact), "value": val,
               "url": info.url if info else "", "path": m.resolver.path_of(b.fact), "at": b.fetched_at,
               "mint": m.resolver.mint, "policy": bool(info and info.id == "policy"), "sha": (info.sha256 if info else "")}
        out.append(E(raw[pos:i]).replace("`", ""))
        out.append(f'<button class="n" data-r="{E(json.dumps(rec), quote=True)}">{E(b.number.strip(chr(96)))}</button>')
        pos = i + len(b.number)
    out.append(E(raw[pos:]).replace("`", ""))
    return "".join(out)


CREDIT = ('<span class="source-credit">Powered by <a href="https://www.coingecko.com/en/api/"'
          ' rel="noopener noreferrer">CoinGecko API</a>. On-chain data provided by '
          '<a href="https://www.geckoterminal.com/" rel="noopener noreferrer">GeckoTerminal</a>'
          ' and Solana JSON-RPC.</span>')


def _identity_receipt(row) -> str:
    if not row.source:
        return ""
    parts = [E(row.source)]
    if row.path:
        parts.append("Address field: " + E(row.path))
    if row.fetched_at:
        parts.append("Fetched (UTC): " + E(row.fetched_at))
    if row.sha256:
        parts.append("SHA-256: " + E(row.sha256))
    return "<details><summary>Identity source</summary><p><code>" + "<br>".join(parts) + "</code></p></details>"


def _identity_panel(selected, catalog, *, example=False) -> str:
    out = ['<aside class="hero identity"><h3>Check the token address</h3>']
    if example:
        out.append("<p><b>Synthetic demo:</b> These are made-up records, not live tokens or scam findings.</p>")
    if selected is None:
        out.append("<p>Not checked: this replay has no usable, consistent identity record for this mint.</p>")
    else:
        out.append(f"<p>Selected: <b>{E(selected.name)}</b> ({E(selected.symbol)})<br>"
                   f"Solana mint: <code>{E(selected.mint)}</code></p>" + _identity_receipt(selected))
        hits = matches(selected, catalog)
        if hits:
            out.append("<p><b>Look-alike warning: different mint addresses.</b> "
                       "Compare the full address with a source you already trust.</p><ul>")
            for reason, row in hits:
                out.append(f"<li><b>{E(reason)}</b> · {E(row.name)} ({E(row.symbol)})<br>"
                           f"<code>{E(row.mint)}</code>{_identity_receipt(row)}</li>")
            out.append("</ul>")
        else:
            out.append("<p>No other match in this small recorded set. Other tokens were not searched.</p>")
    out.append("<p>This check cannot tell which token is genuine or safe.</p></aside>")
    return "".join(out)


def _identity_example() -> str:
    example = example_identities()
    return ('<section class="case" id="c-identity"><h2>Same name, different token</h2>'
            '<p class="lead">On Solana two tokens can share a name. Their full mint addresses identify different tokens.</p>'
            + _identity_panel(example[0], example, example=True) + "</section>")


def _case(folder: str, label: str, blurb: str, identities) -> str:
    d = ROOT / "fixtures" / folder
    store = EvidenceStore.load(d)
    mint = (d / "_mint.txt").read_text().strip()
    m = analyze(mint, store)
    c = m.counts()
    name = m.resolver.try_value("cg.name")[0] or m.resolver.try_value("gt.name")[0] or "Unknown token"
    out = [f'<section class="case" id="c-{folder}"><h2 style="margin-top:4px">{E(name)} · recorded case</h2>',
           f'<p class="lead">{E(blurb)}<br>{CREDIT}</p>',
           '<div class="score">'
           f'<div class="pill ok"><b>{c["verified"]}</b><span>sentences verified</span></div>'
           f'<div class="pill bad"><b>{c["removed"]}</b><span>removed, with reason</span></div>'
           f'<div class="pill hold"><b>{c["held"]}</b><span>held, not verified</span></div>'
           f'<div class="pill"><b>{c["numbers_bound"]}</b><span>numbers pinned to a field</span></div>'
           f'<div class="pill"><b>{c["flags_high"]} / {c["flags_medium"]}</b><span>red flags high / medium</span></div></div>',
           f'<p class="lead">Mint <code>{E(mint)}</code>. Click any <button class="n" style="pointer-events:none">purple number</button> to open its receipt.</p>']
    catalog = list(identities.values())
    out.append(_identity_panel(identities.get(folder), catalog))
    flags = [r for r in m.kept if r.claim.kind == "flag"]
    facts = [r for r in m.kept if r.claim.kind != "flag"]
    if flags:
        out.append("<h2>Red flags</h2><ul class='cl'>")
        for r in flags:
            out.append(f'<li class="{E(r.claim.severity)}"><span class="sev {E(r.claim.severity)}">{E(r.claim.severity)}</span>{_sentence(m, r)}</li>')
        out.append("</ul>")
    out.append("<h2>What the data says</h2><ul class='cl'>" + "".join(f"<li>{_sentence(m, r)}</li>" for r in facts) + "</ul>")
    if m.removed or m.held:
        out.append("<h2>Not shown as verified</h2><ul class='cl'>")
        for r in m.removed:
            out.append(f'<li class="removed"><span class="t">{E(r.claim.text)}</span><div class="why">REMOVED · {_reason_html(r.reasons)}</div></li>')
        for r in m.held:
            out.append(f'<li class="held">{_sentence(m, r)}<div class="why">HELD · {_reason_html(r.reasons)}</div></li>')
        out.append("</ul>")
    rows = []
    for ev in m.store.items.values():
        h = ev.sha256[:12] if ev.status == "ok" else "error: " + E(ev.error[:50])
        call = ev.url if ev.method == "GET" else f"POST {ev.url} ({(ev.request or {}).get('method', '')})"
        when = ("Local policy rule; not fetched live" if ev.id == "policy"
                else (ev.fetched_at or "Fetch time not recorded"))
        rows.append(f"<tr><td>{E(ev.label)}</td><td>{E(call)}</td><td>{E(when)}</td><td>{h}</td></tr>")
    out.append("<details><summary>All receipts (sources)</summary><table><tr><th>Source</th><th>Call</th><th>Fetched (UTC)</th><th>sha256</th></tr>"
               + "".join(rows) + "</table></details></section>")
    return "".join(out)


def _added_meaning_demo() -> str:
    """Exercise the same memo admission path as the regular recorded cases."""
    from .verify import Claim

    d = ROOT / "fixtures" / "bonk"
    store = EvidenceStore.load(d)
    mint = (d / "_mint.txt").read_text().strip()
    pin = [("$188.54M", "cg.market_cap_usd")]
    samples = [
        ("Market cap doubled to $188.54M.", "unsupported comparison"),
        ("Market cap is $188.54M, yesterday's value.", "unsupported historical date"),
        ("Market cap is $188.54M excluding reserves.", "unsupported scope"),
        ("At the opening bell, market cap was $188.54M.", "unsupported observation time"),
        ("Market cap recovered to $188.54M.", "unsupported change"),
        ("Market cap on circulating units alone is $188.54M.", "unsupported denominator"),
        ("Market cap is $188.54M.", "free text cannot grant itself verified status"),
    ]
    external = [Claim(text, id=f"review-{i}", pins=pin, origin="template")
                for i, (text, _) in enumerate(samples)]
    memo = analyze(mint, store, extra_claims=external)
    generated = [r for r in memo.kept if any(b.fact == "cg.market_cap_usd" for b in r.bindings)]
    items = []
    for r, why in [(r, "internally generated from the recorded fields") for r in generated[:1]] + [
        (r, samples[int(r.claim.id.split("-")[-1])][1])
        for r in memo.results if r.claim.id.startswith("review-")
    ]:
        cls = {"UNVERIFIED": "held", "REMOVED": "removed"}.get(r.status, "")
        items.append(
            f'<li class="{cls}">{_sentence(memo, r)}'
            f'<div class="why"><span class="badge {r.status}">{r.status}</span> {E(why)}'
            + (f' · {_reason_html(r.reasons)}' if r.reasons else '') + '</div></li>'
        )
    return ("<h2>Correct number, added meaning</h2>"
            "<p class='lead'>Only internally built, source-backed sentences can be verified. For held free text, "
            "click a purple number to inspect its source without verifying the sentence.<br>" + CREDIT + "</p>"
            "<ul class='cl'>" + "".join(items) + "</ul>")


def _fool() -> str:
    rows = run_cases()
    st = {"caught": 0, "bad": 0}
    body = []
    for r in rows:
        why = r.get("why", "")
        body.append(f'<tr><td>{E(r["group"])}</td><td>{E(r["text"])}</td><td>{E(why)}</td>'
                    f'<td><span class="badge {r["got"]}">{("FIELD MATCH" if r["got"] == "VERIFIED" else r["got"])}</span> {" ".join(f"<span class=code>{E(c)}</span>" for c in r["got_codes"] if c in r["expect_codes"] or r["got"] != "VERIFIED")}</td></tr>')
    ok = sum(r["pass"] for r in rows)
    wrongly = sum(1 for r in rows if r["got"] == "VERIFIED" and r["expect"] != "VERIFIED")
    selfs = [run_case(p) for p in sorted((ROOT / "fixtures").iterdir()) if p.is_dir() and not p.name.startswith("_")]
    caught = sum(s["planted_caught"] for s in selfs); tot = sum(s["planted_total"] for s in selfs)
    return ('<section class="case" id="c-fool"><h2 style="margin-top:4px">Try to fool it · fixed look-alike cases</h2>'
            '<p class="lead">Each row is a sentence a careless writer could produce. The value is often <b>right</b> but belongs to a different field, '
            'has the wrong unit, is out of date, is backed by only one source, or adds a meaning (doubled, yesterday, excluding reserves) the source does not support. '
            'The fixed table checks evidence bindings. A field match is not permission to show a free-text sentence as verified in the memo.</p>'
            + _added_meaning_demo() +
            f'<div class="score"><div class="pill ok"><b>{ok}/{len(rows)}</b><span>evidence checks behave as expected</span></div>'
            f'<div class="pill bad"><b>{wrongly}</b><span>look-alikes wrongly verified by the field checker</span></div>'
            f'<div class="pill"><b>{caught}/{tot}</b><span>planted fabrications removed (author-written self-test)</span></div></div>'
            '<table><tr><th>Family</th><th>Sentence</th><th>What is wrong (or right)</th><th>Result</th></tr>' + "".join(body) + "</table></section>")


def build(out: Path | None = None) -> Path:
    out = out or ROOT / "site" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    tabs = "".join(f'<button data-t="c-{f}" aria-selected="false">{E(l)}</button>' for f, l, _ in CASES) + '<button data-t="c-identity" aria-selected="false">Same-name check</button><button data-t="c-fool" aria-selected="false">Try to fool it</button><button data-t="c-workbench" aria-selected="false">Local workbench</button>'
    identities = {}
    for folder, _, _ in CASES:
        d = ROOT / "fixtures" / folder
        mint = (d / "_mint.txt").read_text().strip()
        row = recorded_identity(mint, EvidenceStore.load(d))
        if row is not None:
            identities[folder] = row
    secs = "".join(_case(*c, identities) for c in CASES) + _identity_example() + _fool() + render_workbench(ROOT, CASES)
    workbench_js = (ROOT / "receipts" / "workbench.js").read_text(encoding="utf-8")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>Receipts: check the receipts before you buy a Solana token</title><style>{CSS}</style>"
            f"<header>{LOGO}<div><h1>Receipts</h1><p>Inspect the source for each pinned number. A sentence is verified, removed or held; a number receipt alone does not verify the sentence.</p></div></header>"
            f"<nav>{tabs}</nav><main>{secs}</main>"
            "<footer>Replay of recorded responses: no network, no key, nothing to install. Read-only research; Receipts never trades, signs or connects a wallet. Not financial advice.<br>"
            f"{CREDIT} Made by inunanba.</footer>"
            f"<div id=rc></div><script>{JS}</script><script>{workbench_js}</script></html>")
    assert "x-cg-pro-api-key" not in page.lower() and "CG-" not in page
    out.write_text(page, encoding="utf-8")
    return out
