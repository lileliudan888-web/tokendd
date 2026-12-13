"""Offline unit tests for the deterministic analysis layer (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from tokendd.analyze import analyze, chart_stats, holder_concentration, is_solana_address

COIN = {
    "id": "testcoin", "name": "TestCoin", "symbol": "tst", "market_cap_rank": 900,
    "categories": ["Meme"], "genesis_date": "2024-01-01",
    "links": {"homepage": ["https://example.com"], "repos_url": {"github": []}},
    "tickers": [{"trust_score": "green"}, {"trust_score": "red"}],
    "market_data": {
        "current_price": {"usd": 0.01}, "market_cap": {"usd": 10_000_000},
        "fully_diluted_valuation": {"usd": 100_000_000},
        "total_volume": {"usd": 50_000},
        "ath_change_percentage": {"usd": -95.0},
        "price_change_percentage_24h": -5.0,
        "price_change_percentage_7d": -20.0,
        "price_change_percentage_30d": -60.0,
        "circulating_supply": 1e9, "total_supply": 1e10, "max_supply": None,
    },
}
SOLANA = {
    "mint_info": {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                            "data": {"parsed": {"info": {
                                "mintAuthority": "SomeKey1111111111111111111111111111111111",
                                "freezeAuthority": None, "decimals": 6,
                                "isInitialized": True}}}}},
    "token_supply": {"value": {"uiAmount": 1e10}},
    "largest_accounts": {"value": [{"uiAmount": 4e9}, {"uiAmount": 2e9}]},
}


def test_address_detection():
    assert is_solana_address("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263")  # BONK mint
    assert not is_solana_address("BONK")
    assert not is_solana_address("0x" + "ab" * 20)


def test_flags_fire():
    result = analyze(COIN, None, SOLANA)
    titles = {f["title"] for f in result["flags"]}
    assert "Thin liquidity" in titles            # 0.5% vol/mcap
    assert "Heavy future dilution" in titles     # FDV 10x mcap
    assert "Deep below all-time high" in titles  # -95%
    assert "Mint authority still active" in titles
    assert "Concentrated holder base" in titles  # top10 = 60%
    assert result["score"] < 35
    assert all(f["evidence"] and f["source"] for f in result["flags"])


def test_chart_stats():
    chart = {"prices": [[0, 100], [1, 120], [2, 60], [3, 90]],
             "total_volumes": [[0, 10], [1, 20]]}
    s = chart_stats(chart)
    assert abs(s["change_pct"] + 10.0) < 1e-9
    assert abs(s["max_drawdown_pct"] + 50.0) < 1e-9


def test_holder_concentration():
    h = holder_concentration({"value": [{"uiAmount": 30}, {"uiAmount": 10}]}, 100)
    assert h["top1_pct"] == 30.0 and h["top10_pct"] == 40.0


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
