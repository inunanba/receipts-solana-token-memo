from receipts.evidence import Evidence, EvidenceStore

T = "2026-12-03T03:00:00Z"
MINT = "TestMint1111111111111111111111111111111111"


def store(mint_auth=None, freeze_auth=None, gt_mint="no", gt_freeze="no", top10="12.5", liq="500000",
          fdv="10000000", vol="400000", honeypot="no", extensions=None, cg=True, created="2026-11-01T03:00:00Z"):
    s = EvidenceStore()
    if cg:
        s.add(Evidence("cg_coin", "cg", "https://api.coingecko.com/api/v3/coins/solana/contract/MINT", fetched_at=T, body={
            "name": "Test Token", "symbol": "tst", "market_cap_rank": 900, "contract_address": MINT, "platforms": {"solana": MINT},
            "market_data": {"current_price": {"usd": 0.5}, "market_cap": {"usd": 9_800_000},
                            "total_volume": {"usd": 1_200_000}, "price_change_percentage_24h": -3.21}}))
    else:
        s.add(Evidence("cg_coin", "cg", "https://api.coingecko.com/x", fetched_at=T, status="error", error="HTTPError: 404"))
    s.add(Evidence("gt_token", "gt", "https://api.geckoterminal.com/x", fetched_at=T, body={"data": {"attributes": {
        "address": MINT, "name": "Test Token", "symbol": "TST", "price_usd": "0.501", "fdv_usd": fdv, "total_reserve_in_usd": liq,
        "volume_usd": {"h24": vol}, "normalized_total_supply": "20000000.0"}}}))
    s.add(Evidence("gt_info", "gt", "https://api.geckoterminal.com/x/info", fetched_at=T, body={"data": {"attributes": {
        "address": MINT, "holders": {"count": 4321, "distribution_percentage": {"top_10": top10}},
        "mint_authority": gt_mint, "freeze_authority": gt_freeze, "is_honeypot": honeypot, "gt_score": 50.0}}}))
    s.add(Evidence("gt_pools", "gt", "https://api.geckoterminal.com/x/pools", fetched_at=T, body={"data": [
        {"attributes": {"name": "TST / SOL", "reserve_in_usd": "300000", "pool_created_at": created},
         "relationships": {"base_token": {"data": {"id": "solana_" + MINT}}, "quote_token": {"data": {"id": "solana_SOLmint"}}}}]}))
    info = {"decimals": 6, "supply": "20000000000000", "mintAuthority": mint_auth, "freezeAuthority": freeze_auth}
    program = "spl-token"
    if extensions is not None:
        info["extensions"] = extensions
        program = "spl-token-2022"
    s.add(Evidence("rpc_mint", "rpc", "https://api.mainnet-beta.solana.com", method="POST", fetched_at=T,
                   request={"params": [MINT]},
                   body={"result": {"value": {"data": {"parsed": {"info": info}, "program": program}}}}))
    s.add(Evidence("rpc_largest", "rpc", "https://api.mainnet-beta.solana.com", method="POST", fetched_at=T,
                   request={"params": [MINT]},
                   body={"result": {"value": [{"amount": "1000000000000"}] * 10 + [{"amount": "1"}] * 10}}))
    return s
