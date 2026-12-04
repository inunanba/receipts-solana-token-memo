"""Builds the fixed adversarial evidence sets in adversarial/stores/ (deterministic: fixed times, fixed values).

Run once; the output is committed so anyone can re-run the cases without this script:
    python3 adversarial/build.py && python3 -m receipts adversarial
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.helpers import MINT, store  # noqa: E402

OUT = Path(__file__).resolve().parent / "stores"


def build() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    # 1. several fields share one value ($9.80M): market cap, 24h volume (CoinGecko), DEX liquidity
    s = store(liq="9800000", fdv="980000000", top10="40.6")
    s.items["cg_coin"].body["market_data"]["total_volume"]["usd"] = 9_800_000
    s.items["cg_coin"].sha256 = ""
    s.add(s.items["cg_coin"])
    s.save(OUT / "collide")
    # 2. CoinGecko response is three days older than everything else
    s = store()
    s.items["cg_coin"].fetched_at = "2026-11-30T03:00:00Z"
    s.save(OUT / "stale")
    # 3. one side of a cross-check could not be fetched
    s = store()
    gi = s.items["gt_info"]
    gi.status, gi.error, gi.body, gi.sha256 = "error", "HTTPError: 503", None, ""
    s.save(OUT / "oneside")
    # 4. a response that is about a different token
    s = store()
    s.items["gt_token"].body["data"]["attributes"]["address"] = "SomeOtherMint2222222222222222222222222222222"
    s.items["gt_token"].sha256 = ""
    s.add(s.items["gt_token"])
    s.save(OUT / "subject")
    # 5. a stored response edited after it was hashed
    s = store()
    s.items["cg_coin"].body["market_data"]["market_cap"]["usd"] = 1
    s.save(OUT / "tamper")
    # 6. a coin that lives on several chains: main contract is elsewhere, the Solana address is under platforms (honest)
    s = store()
    s.items["cg_coin"].body["contract_address"] = "0x6c3ea9036406852006290770bedfcaba0e23a0e8"
    s.items["cg_coin"].sha256 = ""
    s.add(s.items["cg_coin"])
    s.save(OUT / "multichain")
    # 7. CoinGecko answered with a different coin: neither the main contract nor platforms mention our mint
    s = store()
    s.items["cg_coin"].body["contract_address"] = "0x6c3ea9036406852006290770bedfcaba0e23a0e8"
    s.items["cg_coin"].body["platforms"] = {"ethereum": "0x6c3ea9036406852006290770bedfcaba0e23a0e8"}
    s.items["cg_coin"].sha256 = ""
    s.add(s.items["cg_coin"])
    s.save(OUT / "wrongcoin")
    for d in OUT.iterdir():
        (d / "_mint.txt").write_text(MINT + "\n")


if __name__ == "__main__":
    build()
    print("built", sorted(p.name for p in OUT.iterdir()))
