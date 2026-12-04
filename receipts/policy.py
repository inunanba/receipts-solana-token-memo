"""Red-flag thresholds. Stored as evidence so the memo can cite its own rules."""
DEFAULT_POLICY = {
    "top10_max_pct": 30.0,
    "min_liq_to_mcap_pct": 1.0,
    "max_vol_to_liq": 20.0,
    "min_pool_age_days": 7.0,
    "max_price_gap_pct": 5.0,
    "max_spread_minutes": 60.0,
    "_units": {
        "top10_max_pct": "pct", "min_liq_to_mcap_pct": "pct", "max_vol_to_liq": "ratio",
        "min_pool_age_days": "days", "max_price_gap_pct": "pct", "max_spread_minutes": "plain",
    },
}
