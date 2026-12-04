"""Parse numbers the way a reader sees them, with the precision the text implies."""
from __future__ import annotations

import re
from dataclasses import dataclass

_UNITS = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}

# $1,234.5M | 40.6% | 3.5x | 1,021,313 | 0.000002120
NUM_RE = re.compile(
    r"(?P<pre>\$)?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?P<unit>[KMBT](?![A-Za-z])|%|x(?![A-Za-z]))?"
)
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?")
_LABEL_BEFORE = re.compile(r"(?:top|Top|rank #?|#)\s*$")
_LABEL_AFTER = re.compile(r"^\s*largest\b")


@dataclass(frozen=True)
class Num:
    text: str
    value: float
    tol: float  # half of the last shown digit, in absolute terms
    kind: str  # usd | pct | ratio | plain
    start: int = 0
    end: int = 0

    def matches(self, actual: float, kind_hint: str | None = None) -> bool:
        if kind_hint and self.kind != "plain" and kind_hint != self.kind:
            return False
        return abs(self.value - actual) <= self.tol + 1e-12 * max(1.0, abs(actual))


def find_numbers(text: str) -> list[Num]:
    masked = _DATE_RE.sub(lambda m: "#" * len(m.group()), text)
    out: list[Num] = []
    for m in NUM_RE.finditer(masked):
        start, end = m.span()
        # skip label numbers: "24h", "top 10", "#1", digits glued to letters (addresses, tickers)
        if end < len(masked) and masked[end].isalnum():
            continue
        if start > 0 and (masked[start - 1].isalnum() or masked[start - 1] in "_#"):
            continue
        if start > 1 and masked[start - 1] == "-" and masked[start - 2].isalpha():  # Token-2022, spl-token-2022
            continue
        if _LABEL_BEFORE.search(masked[:start]) or _LABEL_AFTER.search(masked[end:]):
            continue
        raw = m.group("num").replace(",", "")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        unit = m.group("unit") or ""
        mult = _UNITS.get(unit, 1.0)
        value = float(raw) * mult
        tol = 0.5 * (10 ** -decimals) * mult
        kind = "usd" if m.group("pre") else "pct" if unit == "%" else "ratio" if unit == "x" else "plain"
        out.append(Num(m.group(), value, tol, kind, start, end))
    return out


def fmt_usd(v: float) -> str:
    a = abs(v)
    if a >= 1e12:
        return f"${v / 1e12:.2f}T"
    if a >= 1e9:
        return f"${v / 1e9:.2f}B"
    if a >= 1e6:
        return f"${v / 1e6:.2f}M"
    if a >= 1e3:
        return f"${v / 1e3:.1f}K"
    if a >= 1:
        return f"${v:.2f}"
    if a == 0:
        return "$0"
    # 4 significant digits for tiny prices
    s = f"{v:.4g}"
    if "e" in s:
        mant, exp = s.split("e")
        digits = -int(exp) + max(0, len(mant.replace("-", "").replace(".", "")) - 1)
        s = f"{v:.{digits}f}"
    return f"${s}"


def fmt_pct(v: float, decimals: int = 1) -> str:
    return f"{v:.{decimals}f}%"


def fmt_count(v: float) -> str:
    return f"{int(round(v)):,}"


def fmt_ratio(v: float) -> str:
    return f"{v:.1f}x"
