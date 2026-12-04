"""The verifier. A sentence is VERIFIED only if every number, name and yes/no in it is pinned to a field,
and the pinned evidence really says that, about this token, at a consistent time.

Matching a value is never enough. For each number the verifier checks, in order:
  pin       the sentence says which fact the number comes from (no guessing from the value)
  field     the words in front of the number name that field (market cap is not volume)
  unit      $ / % / x / plain agree with the field
  value     the number equals the stored value at the precision the text shows
  subject   the stored response is about this token (read from the response, not from our label)
  time      all evidence behind the sentence was fetched in one window, and none is older than the rest

Outcomes: VERIFIED, REMOVED (wrong or unsupported, with reason codes), UNVERIFIED (held: the sentence may be
right, but it does not say where a number comes from, the value fits several fields, or it adds a comparison,
time or qualifier the stored evidence does not support; it is never shown as verified).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .facts import FACTS, FACT_INDEX, POL, Resolver, terms_for
from .numbers import find_numbers

_COMPAT = {"usd": {"usd"}, "pct": {"pct"}, "ratio": {"ratio"},
           "plain": {"count", "tokens", "days", "hours", "minutes", "plain"}}
_BOUNDARY = re.compile(r"[.;:!?]\s")

REASONS = {
    "NO_SOURCE": "a number or statement has no data behind it",
    "UNKNOWN_FACT": "the sentence points at a field Receipts does not have",
    "FIELD_MISMATCH": "the words in front of the number name a different field than the one it points at",
    "UNIT_MISMATCH": "the unit shown ($, %, x or plain) does not fit the field it points at",
    "VALUE_MISMATCH": "the number differs from the stored data",
    "POLARITY_MISMATCH": "the wording says the opposite of what the sentence claims to check",
    "SUBJECT_MISMATCH": "the stored response is about a different token",
    "PIN_NOT_IN_TEXT": "a pin does not match anything written in the sentence",
    "SOURCE_UNAVAILABLE": "the cited data could not be fetched or is missing",
    "SOURCE_UNKNOWN": "the source says 'unknown', so the statement cannot be confirmed",
    "SOURCE_CONFLICT": "two sources disagree, so the statement cannot be confirmed",
    "STALE": "the cited data is older than, or fetched at a different time from, the rest",
    "TAMPERED": "a stored response no longer matches its recorded hash",
    "UNPINNED_NUMBER": "the number says nothing about where it comes from (held, not verified)",
    "AMBIGUOUS_SOURCE": "the value fits more than one field, so it cannot be tied to one (held, not verified)",
    "FREE_TEXT_NOT_VERIFIED": "number receipts do not verify the meaning of a freely written sentence",
    "UNGROUNDED_QUALIFIER": "the sentence adds a comparison, time or qualifier that the stored evidence does not support (held, not verified)",
}
HELD = {"UNPINNED_NUMBER", "AMBIGUOUS_SOURCE", "UNGROUNDED_QUALIFIER", "FREE_TEXT_NOT_VERIFIED"}

# Phrases that add meaning beyond the pinned number. A match is held unless a cited field backs it.
# `bakers` are substrings of fact keys that support the phrase; empty means nothing in the store backs it.
_MODIFIERS: list[tuple[str, tuple[str, ...], str]] = [
    (r"\bdoubl(?:e[ds]?|ing)\b", (), "doubled"),
    (r"\bhalved?\b", (), "halved"),
    (r"\btripled?\b", (), "tripled"),
    (r"\btwice\b", (), "twice"),
    (r"\b(?:two|2) times\b", (), "two times"),
    (r"\b(?:two|three)fold\b", (), "fold change"),
    (r"倍増", (), "倍増"),
    (r"半減", (), "半減"),
    (r"\bup from\b", (), "up from"),
    (r"\bdown from\b", (), "down from"),
    (r"\bcompared (?:to|with)\b", (), "compared to"),
    (r"\byesterday(?:'s)?(?:\s+value)?\b", (), "yesterday"),
    (r"昨日(?:の値)?", (), "昨日"),
    (r"\blast (?:week|month|year|session)(?:'s)?\b", (), "last period"),
    (r"\bprevious (?:day|close|value|session|week|month)\b", (), "previous period"),
    (r"\ba year ago\b", (), "a year ago"),
    (r"先週", (), "先週"),
    (r"先月", (), "先月"),
    (r"\bexclud(?:e|es|ing|ed)\b", (), "excluding"),
    (r"\bnet of\b", (), "net of"),
    (r"\bafter (?:deducting|removing)\b", (), "after deducting"),
    (r"準備金を除く", (), "準備金を除く"),
    (r"を除く", (), "を除く"),
    (r"\binclud(?:e|es|ing|ed)\s+(?:reserves?|treasury|locked|vested|team|insiders?)\b", (), "including reserves or similar"),
    # comparatives / 24h wording that templates do use, and that change_* / 24h fields back
    (r"\b(?:rose|fell|increased|decreased)\b", ("change_",), "rose/fell"),
    (r"\bover the last day\b", ("change_24h", "volume_24h", "24h"), "over the last day"),
]


@dataclass
class Claim:
    text: str
    cites: list[str] = field(default_factory=list)  # fields the sentence relies on (unnumbered facts, times)
    asserts: list[tuple[str, Any]] = field(default_factory=list)  # (yes/no fact key, expected value)
    kind: str = "fact"  # fact | flag | note
    severity: str = ""  # HIGH | MEDIUM | INFO (flags)
    id: str = ""
    pins: list[tuple[str, str]] = field(default_factory=list)  # (number or `name` exactly as written, fact key)
    origin: str = "freeform"  # "template" if assembled by the drafter from source-backed sentences


@dataclass
class Binding:
    number: str
    fact: str
    value: Any
    evidence: list[str]
    fetched_at: str = ""


@dataclass
class Result:
    claim: Claim
    status: str  # VERIFIED | REMOVED | UNVERIFIED
    reasons: list[tuple[str, str]] = field(default_factory=list)
    bindings: list[Binding] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        return self.status == "VERIFIED"


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def _has(words_alts, text: str) -> bool:
    t = text.lower()
    return any(all(w in t for w in alt) for alt in words_alts)


class Verifier:
    def __init__(self, resolver: Resolver, max_spread_minutes: float = 60.0):
        self.r = resolver
        self.max_spread = max_spread_minutes
        self._tampered = set(resolver.store.integrity_problems())
        times = [_ts(e.fetched_at) for i, e in resolver.store.items.items()
                 if i != "policy" and e.status == "ok" and e.fetched_at]
        self.as_of = max(times) if times else None

    # --- helpers -------------------------------------------------------------------
    def _numeric(self, key: str) -> float | None:
        v, err = self.r.try_value(key)
        if err or isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        return float(v)

    def _evidence_for(self, key: str) -> set[str]:
        try:
            return self.r.evidence_of(key)
        except KeyError:
            return set()

    def _candidates(self, num) -> list[str]:
        """Every field whose value and unit would fit this number (used only to explain a held sentence)."""
        out = []
        for f in FACTS:
            if f.unit not in _COMPAT[num.kind]:
                continue
            v = self._numeric(f.key)
            if v is not None and num.matches(v):
                out.append(f.key)
        return out

    # --- main ----------------------------------------------------------------------
    def check(self, claim: Claim) -> Result:
        """Check evidence bindings. This low-level result is not a memo admission decision."""
        res = Result(claim, "VERIFIED")
        add = lambda code, detail="": res.reasons.append((code, detail))  # noqa: E731

        pinned_keys = [k for _, k in claim.pins]
        keys = list(dict.fromkeys(claim.cites + [k for k, _ in claim.asserts] + pinned_keys))
        unknown = [k for k in keys if not (k.startswith(("policy.", "status:")) or k in FACT_INDEX)]
        for k in unknown:
            add("UNKNOWN_FACT", k)
        keys = [k for k in keys if k not in unknown]

        evs: set[str] = set()
        for k in keys:
            evs |= self._evidence_for(k)
        for ev in sorted(evs & self._tampered):
            add("TAMPERED", ev)
        for ev in sorted(evs):
            problem = self.r.subject_problem(ev)
            if problem:
                add("SUBJECT_MISMATCH", problem)

        for k in keys:
            _, err = self.r.try_value(k)
            if err:
                add("SOURCE_UNAVAILABLE", f"{k}: {err}")

        # yes/no statements: the sentence must name the field, say what it asserts, and the data must agree
        outcomes = []
        for k, expected in claim.asserts:
            if k in unknown:
                continue
            terms = terms_for(k)
            if terms and not _has(terms, claim.text):
                add("FIELD_MISMATCH", f"the sentence does not mention {self.r.label(k)}")
            pol = POL.get(k)
            if pol:
                own, other = (pol[0], pol[1]) if expected else (pol[1], pol[0])
                if _has(other, claim.text) and not _has(own, claim.text):
                    add("POLARITY_MISMATCH", f"{k}: sentence claims {expected} but its words say the opposite")
            v, err = self.r.try_value(k)
            if err:
                continue
            if v is None:
                add("SOURCE_UNKNOWN", k)
            outcomes.append((k, v, expected))
        if outcomes:
            ok = [o for o in outcomes if o[1] == o[2]]
            bad = [o for o in outcomes if o[1] is not None and o[1] != o[2]]
            if bad and ok:
                add("SOURCE_CONFLICT", "; ".join(f"{k}={v}" for k, v, _ in outcomes))
            elif bad:
                add("VALUE_MISMATCH", "; ".join(f"{k}={v} (claimed {e})" for k, v, e in bad))

        # `names` must equal a pinned text value
        text = claim.text
        pins = list(claim.pins)
        for lit in re.findall(r"`[^`]*`", text):
            idx = next((i for i, (t, _) in enumerate(pins) if t == lit), None)
            if idx is None:
                add("NO_SOURCE", f"name {lit} is not pinned to a field")
                continue
            _, k = pins.pop(idx)
            v, err = self.r.try_value(k) if k not in unknown else (None, "UNKNOWN_FACT")
            if err:
                continue
            if self.r.unit(k) != "text" or f"`{v}`" != lit:
                add("VALUE_MISMATCH", f"name {lit} vs {k}={v!r}")
            else:
                res.bindings.append(Binding(lit, k, v, sorted(self._evidence_for(k)), self._when(k)))
        text = re.sub(r"`[^`]*`", "NAME", text)

        # numbers: each must be pinned, then field / unit / value are checked against that one pin
        nums = find_numbers(text)
        prev_end = 0
        for n in nums:
            bounds = [m.end() for m in _BOUNDARY.finditer(text[:n.start])]
            clause_start = max([prev_end] + bounds)
            clause = text[clause_start:n.start]
            prev_end = n.end
            idx = next((i for i, (t, _) in enumerate(pins) if t == n.text), None)
            if idx is None:
                cands = self._candidates(n)
                if not cands:
                    add("NO_SOURCE", f"'{n.text}' matches no stored value")
                elif len(cands) > 1:
                    add("AMBIGUOUS_SOURCE", f"'{n.text}' fits {', '.join(cands[:4])}")
                else:
                    add("UNPINNED_NUMBER", f"'{n.text}' is not pinned (it would fit {cands[0]})")
                continue
            _, k = pins.pop(idx)
            if k in unknown:
                continue
            v, err = self.r.try_value(k)
            if err:
                continue
            unit = self.r.unit(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                add("VALUE_MISMATCH", f"'{n.text}' points at {k}, which is not a number")
                continue
            terms = terms_for(k)
            if terms and not _has(terms, clause):
                add("FIELD_MISMATCH", f"'{n.text}' points at {self.r.label(k)}, but the words before it are: \"{clause.strip()[-60:]}\"")
            if unit not in _COMPAT[n.kind]:
                add("UNIT_MISMATCH", f"'{n.text}' ({n.kind}) vs {k} ({unit})")
            elif not n.matches(float(v)):
                add("VALUE_MISMATCH", f"'{n.text}' vs {k}={float(v):g}")
            else:
                res.bindings.append(Binding(n.text, k, v, sorted(self._evidence_for(k)), self._when(k)))
        for t, k in pins:
            add("PIN_NOT_IN_TEXT", f"{t} -> {k}")

        if claim.kind != "note" and not nums and not claim.asserts and not claim.pins:
            add("NO_SOURCE", "statement has no number or checkable fact")

        # time: one window, and nothing older than the rest of the memo
        times = {}
        for ev_id in evs:
            ev = self.r.store.get(ev_id)
            if ev is not None and ev_id != "policy" and ev.status == "ok" and ev.fetched_at:
                times[ev_id] = _ts(ev.fetched_at)
        if times:
            spread = (max(times.values()) - min(times.values())).total_seconds() / 60
            behind = (self.as_of - min(times.values())).total_seconds() / 60 if self.as_of else 0
            if spread > self.max_spread:
                add("STALE", f"evidence behind this sentence spans {spread:.0f} min")
            elif behind > self.max_spread:
                add("STALE", f"evidence is {behind:.0f} min older than the rest of the memo")

        # comparisons, time words and qualifiers must be backed by a cited field, or the sentence is held
        for rx, bakers, label in _MODIFIERS:
            if not re.search(rx, claim.text, re.I):
                continue
            if bakers and any(b in k for k in keys for b in bakers):
                continue
            add("UNGROUNDED_QUALIFIER", label)
            break

        res.reasons = list(dict.fromkeys(res.reasons))
        codes = {c for c, _ in res.reasons}
        if codes - HELD:
            res.status = "REMOVED"
        elif codes:
            res.status = "UNVERIFIED"
        return res

    def _when(self, key: str) -> str:
        evs = [self.r.store.get(e) for e in self._evidence_for(key)]
        return max((e.fetched_at for e in evs if e is not None and e.id != "policy"), default="")

    def check_free_text(self, claim: Claim) -> Result:
        """Check receipts without authorizing a free-text sentence for a memo."""
        result = self.check(claim)
        if result.status != "REMOVED":
            result.status = "UNVERIFIED"
            result.reasons.append(("FREE_TEXT_NOT_VERIFIED", "Only sentences built by the trusted drafter can be verified."))
        return result

    def check_all(self, claims: list[Claim]) -> list[Result]:
        return [self.check(c) for c in claims]
