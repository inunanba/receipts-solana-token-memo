"""Offline, bounded comparison of recorded Solana identities; not a safety verdict."""
from __future__ import annotations

import dataclasses
import hashlib
import unicodedata

from .evidence import EvidenceStore, canonical_sha256

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def valid_mint(value: object) -> bool:
    if not isinstance(value, str) or not 32 <= len(value) <= 44:
        return False
    n = 0
    for ch in value:
        i = _ALPHABET.find(ch)
        if i < 0:
            return False
        n = n * 58 + i
    return len(value) - len(value.lstrip("1")) + (n.bit_length() + 7) // 8 == 32


def _compact(value: str) -> str:
    s = unicodedata.normalize("NFKC", value).casefold()
    return "".join(ch for ch in s if ch.isalnum())


@dataclasses.dataclass(frozen=True)
class Identity:
    mint: str
    name: str
    symbol: str
    source: str
    path: str
    fetched_at: str
    sha256: str


def recorded_identity(mint: str, store: EvidenceStore) -> Identity | None:
    """Don't use mismatched, malformed or edited sources as identities."""
    if not valid_mint(mint):
        return None
    candidates = []
    for key in ("cg_coin", "gt_token"):
        ev = store.get(key)
        if (not ev or ev.id != key or ev.status != "ok" or ev.subject != mint
                or not isinstance(ev.body, dict) or canonical_sha256(ev.body) != ev.sha256):
            continue
        body = ev.body
        if key == "cg_coin":
            platforms = body.get("platforms")
            addr = platforms.get("solana") if isinstance(platforms, dict) else None
            path = "platforms/solana"
        else:
            data = body.get("data")
            body = data.get("attributes") if isinstance(data, dict) else None
            if not isinstance(body, dict):
                continue
            addr = body.get("address")
            path = "data/attributes/address"
        # An authenticated snapshot of a different address cannot stand in for this one.
        if addr != mint:
            continue
        name, symbol = (body.get(k, "") for k in ("name", "symbol"))
        if not isinstance(name, str) or not isinstance(symbol, str) or not _compact(name):
            continue
        candidates.append(Identity(mint, name, symbol, ev.url, path, ev.fetched_at, ev.sha256))
    if len(candidates) == 2 and (_compact(candidates[0].name), _compact(candidates[0].symbol)) != (
            _compact(candidates[1].name), _compact(candidates[1].symbol)):
        return None  # don't silently promote one conflicting identity
    return candidates[0] if candidates else None


def matches(selected: Identity, known: list[Identity]) -> list[tuple[str, Identity]]:
    """Only compare valid, distinct mints in the supplied, bounded snapshot."""
    if not valid_mint(selected.mint):
        return []
    seen = {selected.mint}
    out = []
    for other in known:
        if not valid_mint(other.mint) or other.mint in seen:
            continue
        reason = None
        if selected.name.strip() and selected.name.strip().casefold() == other.name.strip().casefold():
            reason = "Same name"
        elif _compact(selected.name) and _compact(selected.name) == _compact(other.name):
            reason = "Similar name (spacing or formatting)"
        elif _compact(selected.symbol) and _compact(selected.symbol) == _compact(other.symbol):
            reason = "Same ticker symbol"
        if reason:
            seen.add(other.mint)
            out.append((reason, other))
    return out


def _sample_mint(label: str) -> str:
    """Make deterministic, well-formed example addresses, not network discoveries."""
    raw = hashlib.sha256(("receipts-example:" + label).encode()).digest()
    n = int.from_bytes(raw, "big")
    digits = ""
    while n:
        n, i = divmod(n, 58)
        digits = _ALPHABET[i] + digits
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + digits


def example_identities() -> list[Identity]:
    return [Identity(_sample_mint(key), name, sym, "Synthetic teaching fixture (local; no network)",
                     "", "", "") for key, name, sym in (
        ("reference", "Example Dollar", "XDL"),
        ("same", "Example Dollar", "XDL"),
        ("variant", "Example-Dollar", "XDL2"),
    )]
