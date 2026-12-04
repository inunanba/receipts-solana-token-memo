"""Template drafter: writes the memo as sentences whose every number is pinned to a field. No LLM needed.

Each placeholder like {cg.market_cap_usd} is rendered from the fact AND recorded as a pin, so the verifier
knows exactly which field the sentence says it is quoting. An optional LLM may reword sentences
(receipts/llm.py); the pins travel with the sentence and the verifier checks the reworded text again.
"""
from __future__ import annotations

import re

from .facts import Resolver
from .numbers import fmt_count, fmt_pct, fmt_ratio, fmt_usd
from .verify import Claim

_PH = re.compile(r"\{([a-z0-9_.:]+?)(?::(\d))?\}")


def _tokens(v: float) -> str:
    for div, u in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= div:
            return f"{v / div:.2f}{u}"
    return f"{v:.2f}"


def _render(r: Resolver, key: str, dec: int | None) -> tuple[str, str]:
    """(text shown, pin text) for one placeholder."""
    v = r.value(key)
    unit = r.unit(key)
    if unit == "text":
        return f"`{v}`", f"`{v}`"
    if unit == "usd":
        s = fmt_usd(v)
    elif unit == "pct":
        s = fmt_pct(v, 1 if dec is None else dec)
    elif unit == "ratio":
        s = fmt_ratio(v)
    elif unit == "count":
        s = fmt_count(v)
    elif unit == "tokens":
        s = _tokens(v)
    elif unit in ("days", "hours", "minutes"):
        num = f"{v:.1f}"
        return f"{num} {unit}", num
    else:
        s = f"{v:g}"
    return s, s


def draft(r: Resolver) -> list[Claim]:
    v = lambda k: r.try_value(k)[0]  # noqa: E731
    P = r.policy
    claims: list[Claim] = []

    def add(template, asserts=(), cites=(), kind="fact", severity=""):
        pins: list[tuple[str, str]] = []

        def sub(m):
            shown, pin = _render(r, m.group(1), int(m.group(2)) if m.group(2) else None)
            pins.append((pin, m.group(1)))
            return shown

        text = _PH.sub(sub, template)
        claims.append(Claim(text, list(cites), list(asserts), kind, severity, id=f"c{len(claims) + 1}", pins=pins, origin="template"))

    name_key = "cg.name" if v("cg.name") else "gt.name"
    sym_key = "cg.symbol" if v("cg.symbol") else "gt.symbol"
    nm, sy = "{" + name_key + "}", "{" + sym_key + "}"

    # --- market picture (CoinGecko) ---
    if v("cg.price_usd") is not None:
        add(f"On CoinGecko, {nm} ({sy}) is priced at {{cg.price_usd}}.")
        if v("cg.market_cap_usd") and v("cg.volume_24h_usd") is not None:
            add("Market cap is {cg.market_cap_usd}, and 24h trading volume across markets is {cg.volume_24h_usd}.")
        if v("cg.change_24h_pct") is not None:
            up = v("cg.change_24h_up")
            add(f"The price {'rose' if up else 'fell'} {{cg.change_24h_abs_pct}} over the last day.",
                asserts=[("cg.change_24h_up", up)])
    else:
        add("CoinGecko's coin list has no entry for this token address, so this memo uses onchain data only.",
            asserts=[("status:cg_coin", "error")], kind="flag", severity="INFO")

    # --- DEX picture (CoinGecko onchain) ---
    if v("gt.price_usd") is not None:
        if v("x.price_gap_pct") is not None:
            add("On Solana DEXes it trades at {gt.price_usd}, and the price gap to CoinGecko is {x.price_gap_pct:2}.")
        else:
            add("On Solana DEXes it trades at {gt.price_usd}.")
    if v("gt.liquidity_usd") is not None and v("x.liq_to_mcap_pct") is not None:
        add("DEX liquidity across all pools is {gt.liquidity_usd}, and as a share of FDV it is "
            "{x.liq_to_mcap_pct:2}, with FDV at {gt.fdv_usd}.")
    if v("x.vol_to_liq") is not None:
        add("24h DEX volume is {gt.volume_24h_usd}, and volume to liquidity is {x.vol_to_liq}.")
    if v("gt.top_pool_name") and v("x.top_pool_age_days") is not None:
        age = _age_key(v)
        add("The largest pool is {gt.top_pool_name} with liquidity of {gt.top_pool_liquidity_usd}, created "
            f"{{{age}}} before this check.")

    # --- holders ---
    if v("gt.holders") is not None and v("gt.top10_pct") is not None:
        add("Wallet count is {gt.holders}, and the top 10 holders own {gt.top10_pct} of supply.")
    if v("cg.holders_top10_sum_pct") is not None and v("gt.top10_pct") is not None:
        if v("x.holders_match"):
            add("The ten biggest holders listed by CoinGecko onchain add up to {cg.holders_top10_sum_pct:2}, "
                "matching the top 10 share above; the biggest holder owns {cg.holders_top1_pct:2}.",
                asserts=[("x.holders_match", True)])
        else:
            add("The ten biggest holders listed by CoinGecko onchain add up to {cg.holders_top10_sum_pct:2}, but the "
                "reported top 10 share is {gt.top10_pct:2}; the gap is {x.holders_gap_pct:2}.",
                kind="flag", severity="MEDIUM")
    if v("rpc.top1_pct") is not None and v("cg.holders_top1_pct") is not None:
        if v("x.top1_match"):
            add("On Solana RPC, the biggest holder owns {rpc.top1_pct:2} of supply, and CoinGecko onchain lists "
                "{cg.holders_top1_pct:2} for it.", asserts=[("x.top1_match", True)])
        else:
            add("On Solana RPC, the biggest holder owns {rpc.top1_pct:2} of supply, but CoinGecko onchain lists "
                "{cg.holders_top1_pct:2} for it; the gap is {x.top1_gap_pct:2}.", kind="flag", severity="MEDIUM")
    if v("rpc.top10_accounts_pct") is not None:
        add("On Solana RPC, the 10 largest token accounts hold {rpc.top10_accounts_pct} of supply "
            "(accounts can include pools and exchanges).")
    elif r.try_value("status:rpc_largest")[0] == "error":
        add("The largest token accounts could not be read from Solana RPC this time (public RPC limit), "
            "so that cross-check is marked unknown.", asserts=[("status:rpc_largest", "error")],
            kind="flag", severity="INFO")

    # --- Solana onchain authorities, cross-checked ---
    for what, rk, gk, harm in (
        ("Mint", "rpc.mint_authority_live", "gt.mint_authority_live", "someone can still create new tokens"),
        ("Freeze", "rpc.freeze_authority_live", "gt.freeze_authority_live", "someone can still freeze holders' tokens"),
    ):
        rv, gv = v(rk), v(gk)
        if rv is None and gv is None:
            continue
        primary = rv if rv is not None else gv
        if gv is None or rv is None:
            known = rk if rv is not None else gk
            src = "Solana RPC" if rv is not None else "CoinGecko onchain data"
            other = "CoinGecko onchain data" if rv is not None else "Solana RPC"
            if primary:
                add(f"{what} authority is still live on {src}, so {harm} ({other} could not confirm).",
                    asserts=[(known, True)], kind="flag", severity="HIGH")
            else:
                add(f"{what} authority is revoked on {src} ({other} could not confirm).", asserts=[(known, False)])
            continue
        if rv != gv:
            add(f"Sources disagree about the {what.lower()} authority (Solana RPC and CoinGecko onchain data differ).",
                asserts=[(rk, rv), (gk, gv)], kind="flag", severity="HIGH")
        elif primary:
            add(f"{what} authority is still live, so {harm}.", asserts=[(rk, True), (gk, True)],
                kind="flag", severity="HIGH")
        else:
            add(f"{what} authority is revoked (checked on Solana RPC and CoinGecko onchain data).",
                asserts=[(rk, False), (gk, False)])

    # --- Token-2022 extensions that can take control away from holders ---
    if v("rpc.token_program") == "spl-token-2022":
        risky = [
            ("rpc.permanent_delegate", "HIGH", "A permanent delegate is set, so one address can move or burn anyone's tokens."),
            ("rpc.default_frozen", "HIGH", "New token accounts start frozen, so buyers may not be able to move what they buy."),
            ("rpc.pausable", "HIGH", "The token can be paused, which can stop all transfers."),
            ("rpc.transfer_hook", "MEDIUM", "A transfer hook program runs on every transfer and could block or tax sells."),
        ]
        fired = False
        for key, sev, text in risky:
            if v(key):
                add(text, asserts=[(key, True)], kind="flag", severity=sev)
                fired = True
        if v("rpc.has_transfer_fee"):
            add("The transfer fee is {rpc.transfer_fee_pct:2} on every transfer, paid to the fee authority.",
                asserts=[("rpc.has_transfer_fee", True)], kind="flag", severity="MEDIUM")
            fired = True
        if not fired:
            add("It uses the spl-token-2022 program with none of the risky extensions we check "
                "(permanent delegate, frozen-by-default, pausable, transfer hook, transfer fee).",
                asserts=[(k, False) for k, _, _ in risky] + [("rpc.has_transfer_fee", False)])

    if v("rpc.supply_tokens") is not None and v("x.supply_gap_pct") is None:
        add("Total supply is {rpc.supply_tokens} tokens on Solana RPC.")
    if v("rpc.supply_tokens") is not None and v("x.supply_gap_pct") is not None:
        if v("x.supply_match"):
            add("Total supply is {rpc.supply_tokens} tokens on Solana RPC, and CoinGecko onchain data reports the "
                "same supply.", asserts=[("x.supply_match", True)])
        else:
            add("Total supply is {rpc.supply_tokens} tokens on Solana RPC, but CoinGecko onchain data differs by "
                "{x.supply_gap_pct:3}.", kind="flag", severity="MEDIUM")

    # --- red flags against written rules ---
    def rule(cond_key, policy_key, over, template, sev="MEDIUM"):
        val, lim = v(cond_key), P.get(policy_key)
        if val is None or lim is None:
            return
        if (val > lim) if over else (val < lim):
            add(template, kind="flag", severity=sev)

    rule("gt.top10_pct", "top10_max_pct", True,
         "Top 10 holders own {gt.top10_pct}, above the rule of {policy.top10_max_pct}.")
    rule("x.liq_to_mcap_pct", "min_liq_to_mcap_pct", False,
         "As a share of FDV, DEX liquidity is only {x.liq_to_mcap_pct:2}, below the rule of "
         "{policy.min_liq_to_mcap_pct}; large sells may move the price a lot.")
    rule("x.vol_to_liq", "max_vol_to_liq", True,
         "Volume to liquidity is {x.vol_to_liq}, above the rule of {policy.max_vol_to_liq}; volume may be inflated.")
    if v("x.top_pool_age_days") is not None and P.get("min_pool_age_days") and v("x.top_pool_age_days") < P["min_pool_age_days"]:
        add(f"The largest pool's age is only {{{_age_key(v)}}}, below the rule of {{policy.min_pool_age_days}}.",
            kind="flag", severity="MEDIUM")
    rule("x.price_gap_pct", "max_price_gap_pct", True,
         "The price gap between CoinGecko and DEX is {x.price_gap_pct:2}, above the rule of {policy.max_price_gap_pct}.")
    if v("gt.honeypot") is True:
        add("CoinGecko onchain data marks this token as a possible honeypot (you may not be able to sell).",
            asserts=[("gt.honeypot", True)], kind="flag", severity="HIGH")
    return claims


def _age_key(v) -> str:
    d = v("x.top_pool_age_days")
    if d >= 1:
        return "x.top_pool_age_days"
    if d * 24 >= 1:
        return "x.top_pool_age_hours"
    return "x.top_pool_age_minutes"
