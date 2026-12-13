"""Agent pipeline: resolve query -> fetch evidence -> analyze -> memo.

Resolution order:
  1. Solana mint address (base58, 32-44 chars) -> CoinGecko contract lookup
     on the `solana` platform + direct Solana RPC checks on that mint.
  2. Otherwise treat input as ticker/name -> CoinGecko /search, prefer an
     exact symbol match with the best (lowest) market-cap rank; if the coin
     has a Solana platform address, run the on-chain checks on it too.
"""
from __future__ import annotations

from .analyze import analyze, is_solana_address
from .clients import CoinGecko, Solana
from .memo import render_memo


def _solana_evidence(rpc: Solana, mint: str, sources: list) -> dict:
    evidence = {}
    for key, fn in (
        ("mint_info", rpc.mint_info),
        ("token_supply", rpc.token_supply),
        ("largest_accounts", rpc.largest_accounts),
    ):
        try:
            src = fn(mint)
        except RuntimeError as exc:
            if key != "largest_accounts":
                raise
            # Public RPC rate-limits this heavy call; degrade visibly
            # instead of failing the whole memo. A paid SOLANA_RPC_URL
            # endpoint serves it normally.
            evidence[key] = None
            evidence["largest_accounts_error"] = str(exc)
            continue
        sources.append(src)
        evidence[key] = src.data
    return evidence


def run_diligence(query: str, cg: CoinGecko | None = None,
                  rpc: Solana | None = None) -> dict:
    cg = cg or CoinGecko()
    rpc = rpc or Solana()
    query = query.strip()
    sources = []
    solana_mint = None

    if is_solana_address(query):
        solana_mint = query
        src = cg.get("coingecko coin by solana contract",
                     f"/coins/solana/contract/{query}")
        sources.append(src)
        coin_id = src.data.get("id")
        if not coin_id:
            raise LookupError(f"No CoinGecko coin found for Solana mint {query}")
    else:
        src = cg.get("coingecko search", "/search", {"query": query})
        sources.append(src)
        coins = src.data.get("coins") or []
        if not coins:
            raise LookupError(f"No CoinGecko coin matches '{query}'")
        exact = [c for c in coins if (c.get("symbol") or "").lower() == query.lower()]
        pool = exact or coins
        pool.sort(key=lambda c: c.get("market_cap_rank") or 10**9)
        coin_id = pool[0]["id"]

    src = cg.get("coingecko coin",
                 f"/coins/{coin_id}",
                 {"localization": "false", "tickers": "true",
                  "market_data": "true", "community_data": "false",
                  "developer_data": "false", "sparkline": "false"})
    sources.append(src)
    coin = src.data

    if not solana_mint:
        platforms = coin.get("platforms") or {}
        addr = platforms.get("solana")
        if addr and is_solana_address(addr):
            solana_mint = addr

    chart = None
    try:
        src = cg.get("coingecko market_chart 30d",
                     f"/coins/{coin_id}/market_chart",
                     {"vs_currency": "usd", "days": "30"})
        sources.append(src)
        chart = src.data
    except Exception:
        chart = None  # memo still valid without chart; absence is visible in provenance

    solana = None
    if solana_mint:
        solana = _solana_evidence(rpc, solana_mint, sources)

    analysis = analyze(coin, chart, solana)
    memo = render_memo(query, coin, analysis, sources, solana_mint)
    return {
        "query": query,
        "coin_id": coin_id,
        "name": coin.get("name"),
        "symbol": (coin.get("symbol") or "").upper(),
        "solana_mint": solana_mint,
        "score": analysis["score"],
        "verdict": analysis["verdict"],
        "flags": analysis["flags"],
        "metrics": analysis["metrics"],
        "provenance": [
            {"label": s.label, "locator": s.locator, "retrieved_at": s.retrieved_at}
            for s in sources
        ],
        "memo_markdown": memo,
    }


def screen_long_tail(max_mcap_usd: float = 50_000_000, min_volume_usd: float = 100_000,
                     pages: int = 4, cg: CoinGecko | None = None) -> dict:
    """Long-tail screen: small caps with real turnover, from CoinGecko markets.

    Scans ranked pages and keeps coins under the market-cap ceiling whose
    24h volume clears the floor — the universe the diligence agent then
    deep-dives one by one.
    """
    cg = cg or CoinGecko()
    sources, kept = [], []
    for page in range(1, pages + 1):
        src = cg.get(f"coingecko markets p{page}", "/coins/markets",
                     {"vs_currency": "usd", "order": "market_cap_desc",
                      "per_page": "250", "page": str(page),
                      "price_change_percentage": "24h,7d"})
        sources.append(src)
        for c in src.data or []:
            mcap, vol = c.get("market_cap"), c.get("total_volume")
            if mcap and vol and mcap <= max_mcap_usd and vol >= min_volume_usd:
                kept.append({
                    "id": c.get("id"), "symbol": (c.get("symbol") or "").upper(),
                    "name": c.get("name"), "rank": c.get("market_cap_rank"),
                    "price_usd": c.get("current_price"), "market_cap_usd": mcap,
                    "volume_24h_usd": vol,
                    "volume_to_mcap": vol / mcap if mcap else None,
                    "change_24h_pct": c.get("price_change_percentage_24h"),
                    "change_7d_pct": c.get("price_change_percentage_7d_in_currency"),
                })
    kept.sort(key=lambda x: -(x["volume_to_mcap"] or 0))
    return {
        "criteria": {"max_mcap_usd": max_mcap_usd, "min_volume_usd": min_volume_usd,
                     "pages_scanned": pages},
        "count": len(kept),
        "candidates": kept[:50],
        "provenance": [
            {"label": s.label, "locator": s.locator, "retrieved_at": s.retrieved_at}
            for s in sources
        ],
    }
