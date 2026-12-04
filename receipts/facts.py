"""Facts = named values read from a specific place in a specific evidence body (or derived from such facts)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from .evidence import EvidenceStore


class Missing(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _dig(body: Any, path: tuple) -> Any:
    cur = body
    for p in path:
        if p == "*len":
            return len(cur)
        if isinstance(cur, list) and isinstance(p, int) and -len(cur) <= p < len(cur):
            cur = cur[p]
        elif isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            raise Missing("PATH_MISSING", "/".join(map(str, path)))
    return cur


def _num(v: Any) -> float:
    if v is None:
        raise Missing("VALUE_NULL")
    return float(v)


def _yesno(v: Any) -> bool | None:
    if v in ("yes", True):
        return True
    if v in ("no", False):
        return False
    return None  # "unknown"


def _positive(v: Any) -> float:
    x = _num(v)
    if x <= 0:
        raise Missing("VALUE_NULL", "zero (not indexed yet)")
    return x


def _ext(info: Any, name: str) -> dict | None:
    for e in (info or {}).get("extensions", []) or []:
        if e.get("extension") == name:
            return e.get("state") or {}
    return None


def _fee_bps(info: Any) -> float:
    st = _ext(info, "transferFeeConfig")
    if st is None:
        return 0.0
    return float((st.get("newerTransferFee") or {}).get("transferFeeBasisPoints", 0))


def _sum_accounts(v: Any) -> int:
    if not v:
        raise Missing("VALUE_NULL", "the holder has no token account for this mint")
    return sum(int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"]) for a in v)


def _authority(v: Any) -> bool:
    return v is not None  # True = authority still live


@dataclass(frozen=True)
class FactDef:
    key: str
    unit: str  # usd | pct | ratio | count | bool | text | days | tokens
    label: str
    ev: str | None = None
    path: tuple = ()
    cast: Callable[[Any], Any] = _num
    inputs: tuple = ()
    fn: Callable[..., Any] | None = None


def _days_between(created: str, fetched: str) -> float:
    f = "%Y-%m-%dT%H:%M:%SZ"
    return (datetime.strptime(fetched, f) - datetime.strptime(created, f)).total_seconds() / 86400


_INFO = ("result", "value", "data", "parsed", "info")

FACTS: list[FactDef] = [
    FactDef("cg.name", "text", "Name (CoinGecko)", "cg_coin", ("name",), str),
    FactDef("cg.symbol", "text", "Symbol (CoinGecko)", "cg_coin", ("symbol",), lambda v: str(v).upper()),
    FactDef("cg.price_usd", "usd", "Price (CoinGecko)", "cg_coin", ("market_data", "current_price", "usd")),
    FactDef("cg.market_cap_usd", "usd", "Market cap (CoinGecko)", "cg_coin", ("market_data", "market_cap", "usd")),
    FactDef("cg.volume_24h_usd", "usd", "24h volume, all markets (CoinGecko)", "cg_coin", ("market_data", "total_volume", "usd")),
    FactDef("cg.change_24h_pct", "pct", "24h price change (CoinGecko)", "cg_coin", ("market_data", "price_change_percentage_24h")),
    FactDef("cg.rank", "count", "Market cap rank (CoinGecko)", "cg_coin", ("market_cap_rank",)),
    FactDef("gt.name", "text", "Name (onchain)", "gt_token", ("data", "attributes", "name"), str),
    FactDef("gt.symbol", "text", "Symbol (onchain)", "gt_token", ("data", "attributes", "symbol"), lambda v: str(v).upper()),
    FactDef("gt.price_usd", "usd", "Price (onchain DEX)", "gt_token", ("data", "attributes", "price_usd")),
    FactDef("gt.fdv_usd", "usd", "FDV (onchain)", "gt_token", ("data", "attributes", "fdv_usd")),
    FactDef("gt.liquidity_usd", "usd", "DEX liquidity, all pools (onchain)", "gt_token", ("data", "attributes", "total_reserve_in_usd")),
    FactDef("gt.volume_24h_usd", "usd", "24h DEX volume (onchain)", "gt_token", ("data", "attributes", "volume_usd", "h24")),
    FactDef("gt.supply_tokens", "tokens", "Total supply (onchain)", "gt_token", ("data", "attributes", "normalized_total_supply"),
            _positive),
    FactDef("gt.holders", "count", "Holder count (onchain)", "gt_info", ("data", "attributes", "holders", "count")),
    FactDef("gt.top10_pct", "pct", "Share held by top 10 holders (onchain)", "gt_info",
            ("data", "attributes", "holders", "distribution_percentage", "top_10")),
    FactDef("gt.mint_authority_live", "bool", "Mint authority still live (onchain info)", "gt_info",
            ("data", "attributes", "mint_authority"), _yesno),
    FactDef("gt.freeze_authority_live", "bool", "Freeze authority still live (onchain info)", "gt_info",
            ("data", "attributes", "freeze_authority"), _yesno),
    FactDef("gt.honeypot", "bool", "Honeypot flag (onchain info)", "gt_info", ("data", "attributes", "is_honeypot"), _yesno),
    FactDef("gt.score", "plain", "GT score (onchain info)", "gt_info", ("data", "attributes", "gt_score")),
    FactDef("cg.holders_list", "plain", "Top 10 holders list (CoinGecko onchain, key endpoint)", "cg_holders",
            ("data", "attributes", "holders"), lambda v: [float(h["percentage"]) for h in v]),
    FactDef("gt.pool_count", "count", "Pools returned (onchain)", "gt_pools", ("data", "*len"), int),
    FactDef("gt.top_pool_name", "text", "Top pool (onchain)", "gt_pools", ("data", 0, "attributes", "name"), str),
    FactDef("gt.top_pool_liquidity_usd", "usd", "Top pool liquidity (onchain)", "gt_pools",
            ("data", 0, "attributes", "reserve_in_usd")),
    FactDef("gt.top_pool_created_at", "text", "Top pool created at (onchain)", "gt_pools",
            ("data", 0, "attributes", "pool_created_at"), str),
    FactDef("rpc.mint_authority_live", "bool", "Mint authority still live (Solana RPC)", "rpc_mint",
            ("result", "value", "data", "parsed", "info", "mintAuthority"), _authority),
    FactDef("rpc.freeze_authority_live", "bool", "Freeze authority still live (Solana RPC)", "rpc_mint",
            ("result", "value", "data", "parsed", "info", "freezeAuthority"), _authority),
    FactDef("rpc.token_program", "text", "Token program (Solana RPC)", "rpc_mint", ("result", "value", "data", "program"), str),
    FactDef("rpc.permanent_delegate", "bool", "Token-2022 permanent delegate set (Solana RPC)", "rpc_mint", _INFO,
            lambda i: bool((_ext(i, "permanentDelegate") or {}).get("delegate"))),
    FactDef("rpc.transfer_hook", "bool", "Token-2022 transfer hook set (Solana RPC)", "rpc_mint", _INFO,
            lambda i: bool((_ext(i, "transferHook") or {}).get("programId"))),
    FactDef("rpc.default_frozen", "bool", "Token-2022 new accounts start frozen (Solana RPC)", "rpc_mint", _INFO,
            lambda i: (_ext(i, "defaultAccountState") or {}).get("accountState") == "frozen"),
    FactDef("rpc.pausable", "bool", "Token-2022 pausable extension present (Solana RPC)", "rpc_mint", _INFO,
            lambda i: _ext(i, "pausableConfig") is not None),
    FactDef("rpc.transfer_fee_bps", "plain", "Token-2022 transfer fee in basis points (Solana RPC)", "rpc_mint", _INFO, _fee_bps),
    FactDef("rpc.decimals", "count", "Decimals (Solana RPC)", "rpc_mint", ("result", "value", "data", "parsed", "info", "decimals"), int),
    FactDef("rpc.supply_raw", "plain", "Raw supply (Solana RPC)", "rpc_mint", ("result", "value", "data", "parsed", "info", "supply"), int),
    FactDef("rpc.top1_raw", "plain", "Biggest holder's balance read from Solana RPC (getTokenAccountsByOwner)", "rpc_top1",
            ("result", "value"), lambda v: _sum_accounts(v)),
    FactDef("rpc.largest_raw", "plain", "Largest token accounts (Solana RPC)", "rpc_largest", ("result", "value"),
            lambda v: [int(a["amount"]) for a in v]),
    # derived
    FactDef("cg.holders_top10_sum_pct", "pct", "Sum of the 10 biggest holders' shares (CoinGecko onchain, key endpoint)",
            inputs=("cg.holders_list",), fn=lambda l: sum(l[:10])),
    FactDef("cg.holders_top1_pct", "pct", "Biggest holder's share (CoinGecko onchain, key endpoint)",
            inputs=("cg.holders_list",), fn=lambda l: l[0]),
    FactDef("rpc.top1_pct", "pct", "Biggest holder's share read from Solana RPC",
            inputs=("rpc.top1_raw", "rpc.supply_raw"), fn=lambda a, s: 100 * a / s),
    FactDef("x.top1_gap_pct", "pct", "Gap between the biggest holder's share on Solana RPC and on CoinGecko onchain",
            inputs=("rpc.top1_pct", "cg.holders_top1_pct"), fn=lambda a, b: abs(a - b)),
    FactDef("x.top1_match", "bool", "Biggest holder's share matches between Solana RPC and CoinGecko onchain (gap under 0.1 points)",
            inputs=("x.top1_gap_pct",), fn=lambda g: g < 0.1),
    FactDef("x.holders_gap_pct", "pct", "Gap between summed top 10 holders and the reported top-10 share",
            inputs=("cg.holders_top10_sum_pct", "gt.top10_pct"), fn=lambda a, b: abs(a - b)),
    FactDef("x.holders_match", "bool", "Top-10 share matches the sum of the 10 holders (gap under 0.05 points)",
            inputs=("x.holders_gap_pct",), fn=lambda g: g < 0.05),
    FactDef("rpc.supply_tokens", "tokens", "Total supply (Solana RPC)", inputs=("rpc.supply_raw", "rpc.decimals"),
            fn=lambda s, d: s / 10 ** d),
    FactDef("rpc.top10_accounts_pct", "pct", "Share in the 10 largest token accounts (Solana RPC)",
            inputs=("rpc.largest_raw", "rpc.supply_raw"), fn=lambda l, s: 100 * sum(l[:10]) / s),
    FactDef("cg.change_24h_abs_pct", "pct", "24h price change size (CoinGecko)", inputs=("cg.change_24h_pct",),
            fn=lambda c: abs(c)),
    FactDef("cg.change_24h_up", "bool", "24h price went up (CoinGecko)", inputs=("cg.change_24h_pct",),
            fn=lambda c: c > 0),
    FactDef("x.price_gap_pct", "pct", "Price gap CoinGecko vs onchain DEX", inputs=("cg.price_usd", "gt.price_usd"),
            fn=lambda a, b: abs(a - b) / a * 100),
    FactDef("x.liq_to_mcap_pct", "pct", "DEX liquidity as share of FDV", inputs=("gt.liquidity_usd", "gt.fdv_usd"),
            fn=lambda l, m: l / m * 100),
    FactDef("x.vol_to_liq", "ratio", "24h DEX volume / DEX liquidity", inputs=("gt.volume_24h_usd", "gt.liquidity_usd"),
            fn=lambda v, l: v / l),
    FactDef("x.supply_gap_pct", "pct", "Supply gap Solana RPC vs onchain data", inputs=("rpc.supply_tokens", "gt.supply_tokens"),
            fn=lambda a, b: abs(a - b) / a * 100),
    FactDef("rpc.transfer_fee_pct", "pct", "Token-2022 transfer fee (Solana RPC)", inputs=("rpc.transfer_fee_bps",),
            fn=lambda b: b / 100),
    FactDef("rpc.has_transfer_fee", "bool", "Token-2022 transfer fee above zero (Solana RPC)", inputs=("rpc.transfer_fee_bps",),
            fn=lambda b: b > 0),
    FactDef("x.supply_match", "bool", "Supply matches across sources (gap under 0.001%)", inputs=("x.supply_gap_pct",),
            fn=lambda g: g < 0.001),
    FactDef("x.top_pool_age_days", "days", "Top pool age in days", inputs=("gt.top_pool_created_at", "@gt_pools.fetched_at"),
            fn=_days_between),
    FactDef("x.top_pool_age_minutes", "minutes", "Top pool age in minutes", inputs=("x.top_pool_age_days",),
            fn=lambda d: d * 1440),
    FactDef("x.top_pool_age_hours", "hours", "Top pool age in hours", inputs=("x.top_pool_age_days",), fn=lambda d: d * 24),
]

FACT_INDEX = {f.key: f for f in FACTS}


@dataclass
class Resolver:
    """Re-reads facts from evidence on every call (no cache can drift from the bodies)."""
    store: EvidenceStore
    policy: dict = field(default_factory=dict)
    mint: str = ""

    def subject_problem(self, ev_id: str) -> str | None:
        """None if the stored response is about our token (or cannot be checked); else a description."""
        ev = self.store.get(ev_id)
        if not self.mint or ev is None or ev.status != "ok" or ev_id == "policy":
            return None
        kind, val = subject_of(ev)
        if kind == "none":
            return None
        if kind == "missing":
            return f"{ev_id}: the response does not say which token it is about"
        if kind == "ids":
            return None if self.mint in val.split("|") else f"{ev_id}: pool is about {val}, not {self.mint}"
        return None if val == self.mint else f"{ev_id}: response is about {val}, not {self.mint}"

    def evidence_of(self, key: str) -> set[str]:
        if key.startswith("policy."):
            return {"policy"}
        if key.startswith("status:"):
            return {key[7:]}
        d = FACT_INDEX[key]
        if d.ev:
            return {d.ev}
        out: set[str] = set()
        for i in d.inputs:
            out |= {i[1:].split(".")[0]} if i.startswith("@") else self.evidence_of(i)
        return out

    def unit(self, key: str) -> str:
        if key.startswith("status:"):
            return "text"
        if key.startswith("policy."):
            return self.policy.get("_units", {}).get(key[7:], "plain")
        return FACT_INDEX[key].unit

    def label(self, key: str) -> str:
        if key.startswith("status:"):
            return f"Fetch status of {key[7:]}"
        if key.startswith("policy."):
            return f"Rule: {key[7:]}"
        return FACT_INDEX[key].label

    def value(self, key: str) -> Any:
        if key.startswith("status:"):
            ev = self.store.get(key[7:])
            return "missing" if ev is None else ev.status
        if key.startswith("policy."):
            name = key[7:]
            if name not in self.policy:
                raise Missing("PATH_MISSING", key)
            return self.policy[name]
        if key.startswith("@"):
            ev_id, attr = key[1:].split(".")
            ev = self.store.get(ev_id)
            if ev is None or ev.status != "ok":
                raise Missing("SOURCE_UNAVAILABLE", ev_id)
            return getattr(ev, attr)
        d = FACT_INDEX.get(key)
        if d is None:
            raise Missing("UNKNOWN_FACT", key)
        if d.ev:
            ev = self.store.get(d.ev)
            if ev is None:
                raise Missing("SOURCE_UNAVAILABLE", f"{d.ev} not fetched")
            if ev.status != "ok":
                raise Missing("SOURCE_UNAVAILABLE", f"{d.ev}: {ev.error}")
            return d.cast(_dig(ev.body, d.path))
        args = [self.value(i) for i in d.inputs]
        try:
            return d.fn(*args)
        except ZeroDivisionError:
            raise Missing("NOT_COMPUTABLE", f"{key} divides by zero")

    def try_value(self, key: str) -> tuple[Any, str | None]:
        try:
            return self.value(key), None
        except Missing as m:
            return None, m.reason
        except (TypeError, ValueError) as e:
            return None, f"BAD_VALUE ({e})"

    def path_of(self, key: str) -> str:
        if key.startswith("status:"):
            return "status"
        if key.startswith("policy."):
            return key[7:]
        d = FACT_INDEX[key]
        if d.ev:
            return "/".join(map(str, d.path))
        return "derived(" + ", ".join(d.inputs) + ")"


# --------------------------------------------------------------------------------------
# Pinning metadata. A sentence may only point at a field if its wording names that field.
# TERMS[key] = alternatives; each alternative is a tuple of lowercase words that must ALL appear in the
# words just before the number (numbers) or in the sentence (yes/no facts).
# POL[key] = (words that say True, words that say False) for yes/no facts.
# --------------------------------------------------------------------------------------
TERMS: dict[str, tuple] = {
    "cg.price_usd": (("coingecko", "priced"),),
    "cg.market_cap_usd": (("market cap",),),
    "cg.volume_24h_usd": (("volume", "across markets"),),
    "cg.change_24h_abs_pct": (("price", "rose"), ("price", "fell")),
    "cg.change_24h_up": (("price",),),
    "cg.holders_top10_sum_pct": (("ten biggest holders",), ("10 biggest holders",)),
    "cg.holders_top1_pct": (("biggest holder",), ("coingecko onchain lists",)),
    "rpc.top1_pct": (("solana rpc", "biggest holder"),),
    "x.top1_gap_pct": (("gap",),),
    "x.top1_match": (("biggest holder",),),
    "gt.price_usd": (("dex", "trades"),),
    "x.price_gap_pct": (("gap",),),
    "gt.liquidity_usd": (("liquidity", "all pools"),),
    "x.liq_to_mcap_pct": (("share of fdv",),),
    "gt.fdv_usd": (("fdv",),),
    "gt.volume_24h_usd": (("dex volume",),),
    "x.vol_to_liq": (("volume to liquidity",),),
    "gt.top_pool_liquidity_usd": (("pool", "liquidity"),),
    "x.top_pool_age_days": (("created",), ("age",)),
    "x.top_pool_age_hours": (("created",), ("age",)),
    "x.top_pool_age_minutes": (("created",), ("age",)),
    "gt.holders": (("wallet",),),
    "gt.top10_pct": (("top 10",),),
    "rpc.top10_accounts_pct": (("largest token accounts",),),
    "rpc.supply_tokens": (("supply",),),
    "x.supply_gap_pct": (("differs by",),),
    "rpc.transfer_fee_pct": (("fee",),),
    "x.holders_gap_pct": (("gap",),),
    # yes/no
    "rpc.mint_authority_live": (("mint", "authority"),),
    "gt.mint_authority_live": (("mint", "authority"),),
    "rpc.freeze_authority_live": (("freeze", "authority"),),
    "gt.freeze_authority_live": (("freeze", "authority"),),
    "gt.honeypot": (("honeypot",),),
    "rpc.permanent_delegate": (("permanent delegate",),),
    "rpc.default_frozen": (("frozen",),),
    "rpc.pausable": (("pausab",), ("paused",)),
    "rpc.transfer_hook": (("transfer hook",),),
    "rpc.has_transfer_fee": (("fee",),),
    "x.supply_match": (("supply",),),
    "x.holders_match": (("holders",),),
    "status:cg_coin": (("no entry",),),
    "status:rpc_largest": (("largest token accounts",),),
    "status:cg_holders": (("holders",),),
}
_LIVE = (("still live",), ("revoked",))
POL: dict[str, tuple] = {
    "rpc.mint_authority_live": _LIVE, "gt.mint_authority_live": _LIVE,
    "rpc.freeze_authority_live": _LIVE, "gt.freeze_authority_live": _LIVE,
    "cg.change_24h_up": (("rose",), ("fell",)),
}


def terms_for(key: str) -> tuple:
    if key.startswith("policy."):
        return (("rule",),)
    return TERMS.get(key, ())


def subject_of(ev) -> tuple[str, str]:
    """(kind, value): which token the stored response is actually about, read from the response itself."""
    b = ev.body
    try:
        if ev.id == "cg_coin":
            # a coin on several chains lists its main contract at the top; the Solana one is under platforms
            ids = {str(b.get("contract_address", ""))} | {str(x) for x in (b.get("platforms") or {}).values()}
            ids.discard("")
            if not ids:
                return "missing", ""
            return "ids", "|".join(sorted(ids))
        if ev.id in ("gt_token", "gt_info"):
            return "address", str(b["data"]["attributes"]["address"])
        if ev.id == "gt_pools":
            ids = set()
            for pool in b["data"][:1]:
                rel = pool["relationships"]
                ids |= {rel["base_token"]["data"]["id"], rel["quote_token"]["data"]["id"]}
            return "ids", "|".join(sorted(i.removeprefix("solana_") for i in ids))
        if ev.id == "cg_holders":
            return "id", str(b["data"]["id"]).removeprefix("solana_")
        if ev.id == "rpc_top1":
            mints = {a["account"]["data"]["parsed"]["info"]["mint"] for a in b["result"]["value"]}
            if not mints:
                return "address", str((ev.request or {})["params"][1]["mint"])  # empty answer: asked about our mint
            return ("address", mints.pop()) if len(mints) == 1 else ("address", "|".join(sorted(mints)))
        if ev.id in ("rpc_mint", "rpc_largest"):
            return "address", str((ev.request or {})["params"][0])
    except (KeyError, IndexError, TypeError):
        return "missing", ""
    return "none", ""
