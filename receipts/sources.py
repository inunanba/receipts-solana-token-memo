"""Which public endpoints we read. All read-only."""
from __future__ import annotations

import os

from .evidence import EvidenceStore, Fetcher, api_key

CG_PUBLIC = "https://api.coingecko.com/api/v3"
CG_PRO = "https://pro-api.coingecko.com/api/v3"
GT_PUBLIC = "https://api.geckoterminal.com/api/v2"
SOLANA_RPC = "https://api.mainnet-beta.solana.com"

# fields we drop from the large coin response before storing (kept small; noted in evidence)
_CG_DROP = ("tickers", "description", "localization", "status_updates", "image", "links",
            "detail_platforms", "additional_notices")


def _cg(path: str) -> tuple[str, dict, str]:
    key = api_key()
    if key:
        return f"{CG_PRO}{path}", {"x-cg-pro-api-key": key}, f"{CG_PRO}{path}"
    return f"{CG_PUBLIC}{path}", {}, f"{CG_PUBLIC}{path}"


def _onchain(path: str) -> tuple[str, dict, str]:
    key = api_key()
    if key:
        return f"{CG_PRO}/onchain{path}", {"x-cg-pro-api-key": key}, f"{CG_PRO}/onchain{path}"
    return f"{GT_PUBLIC}{path}", {"Accept": "application/json;version=20230302"}, f"{GT_PUBLIC}{path}"


def collect(mint: str, fetcher: Fetcher | None = None, rpc_url: str | None = None) -> EvidenceStore:
    f = fetcher or Fetcher()
    rpc_url = rpc_url or os.environ.get("SOLANA_RPC_URL", "").strip() or SOLANA_RPC
    rpc_public = rpc_url.split("?")[0]  # drop any query (some RPC providers put a key there)
    store = EvidenceStore()

    url, h, pub = _cg(f"/coins/solana/contract/{mint}")
    ev = f.fetch("cg_coin", "CoinGecko coin by Solana contract", url, headers=h, public_url=pub, subject=mint)
    if ev.status == "ok" and isinstance(ev.body, dict):
        for k in _CG_DROP:
            ev.body.pop(k, None)
        ev.notes = "stored without fields: " + ", ".join(_CG_DROP)
    store.add(ev)

    for ev_id, label, path in (
        ("gt_token", "CoinGecko onchain token (GeckoTerminal)", f"/networks/solana/tokens/{mint}"),
        ("gt_info", "CoinGecko onchain token info: holders, authorities, score", f"/networks/solana/tokens/{mint}/info"),
        ("gt_pools", "CoinGecko onchain top pools for the token", f"/networks/solana/tokens/{mint}/pools"),
    ):
        url, h, pub = _onchain(path)
        store.add(f.fetch(ev_id, label, url, headers=h, public_url=pub, subject=mint))

    if api_key():  # the top-holders endpoint needs a CoinGecko key (keyless returns 401)
        url, h, pub = _onchain(f"/networks/solana/tokens/{mint}/top_holders?holders=10")
        store.add(f.fetch("cg_holders", "CoinGecko onchain top 10 holders (key endpoint)", url, headers=h,
                          public_url=pub, subject=mint))

    store.add(f.fetch("rpc_mint", "Solana RPC getAccountInfo (mint account)", rpc_url, method="POST", public_url=rpc_public, subject=mint,
                      payload={"jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
                               "params": [mint, {"encoding": "jsonParsed"}]}))
    holders = store.get("cg_holders")
    if holders is not None and holders.status == "ok":
        try:
            owner = holders.body["data"]["attributes"]["holders"][0]["address"]
        except (KeyError, IndexError, TypeError):
            owner = None
        if owner:
            store.add(f.fetch("rpc_top1", "Solana RPC getTokenAccountsByOwner (biggest holder, this mint)", rpc_url,
                              method="POST", public_url=rpc_public, subject=mint,
                              payload={"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner",
                                       "params": [owner, {"mint": mint}, {"encoding": "jsonParsed"}]}))
    store.add(f.fetch("rpc_largest", "Solana RPC getTokenLargestAccounts", rpc_url, method="POST", public_url=rpc_public, subject=mint,
                      payload={"jsonrpc": "2.0", "id": 1, "method": "getTokenLargestAccounts", "params": [mint]}))
    return store
