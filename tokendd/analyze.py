"""Deterministic due-diligence analysis.

Every flag carries the metric value that triggered it and the source label
it came from, so a reader can re-derive each claim from the raw payloads
listed in the memo's provenance section. No LLM, no black box: the same
inputs always produce the same memo.
"""
from __future__ import annotations

import math
import re
import statistics

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_solana_address(text: str) -> bool:
    return bool(BASE58_RE.match(text.strip()))


def _f(value):
    return float(value) if isinstance(value, (int, float)) else None


def fmt_usd(v) -> str:
    if v is None:
        return "n/a"
    if abs(v) >= 1e9:
        return f"${v/1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v/1e6:.2f}M"
    if abs(v) >= 1e3:
        return f"${v/1e3:.1f}K"
    if abs(v) >= 1:
        return f"${v:,.2f}"
    return f"${v:.8f}".rstrip("0")


def pct(v, digits=1) -> str:
    return "n/a" if v is None else f"{v:+.{digits}f}%"


def chart_stats(chart: dict) -> dict:
    prices = [p[1] for p in chart.get("prices", []) if len(p) == 2]
    volumes = [p[1] for p in chart.get("total_volumes", []) if len(p) == 2]
    stats = {"points": len(prices)}
    if len(prices) >= 2:
        stats["change_pct"] = (prices[-1] / prices[0] - 1) * 100 if prices[0] else None
        peak, max_dd = prices[0], 0.0
        for p in prices:
            peak = max(peak, p)
            if peak:
                max_dd = min(max_dd, (p / peak - 1) * 100)
        stats["max_drawdown_pct"] = max_dd
        rets = [
            math.log(prices[i] / prices[i - 1])
            for i in range(1, len(prices))
            if prices[i] > 0 and prices[i - 1] > 0
        ]
        if len(rets) >= 2:
            # samples are ~hourly for 30d; annualise is meaningless, report per-sample vol
            stats["sample_volatility_pct"] = statistics.pstdev(rets) * 100
    if volumes:
        stats["avg_daily_volume_usd"] = statistics.mean(volumes)
        stats["last_volume_usd"] = volumes[-1]
    return stats


def holder_concentration(largest: dict, supply_ui) -> dict:
    accounts = (largest or {}).get("value") or []
    amounts = [_f(a.get("uiAmount")) or 0.0 for a in accounts]
    out = {"accounts_returned": len(amounts)}
    if supply_ui and amounts:
        out["top1_pct"] = amounts[0] / supply_ui * 100
        out["top10_pct"] = sum(amounts[:10]) / supply_ui * 100
        out["top20_pct"] = sum(amounts[:20]) / supply_ui * 100
    return out


def analyze(coin: dict, chart: dict | None, solana: dict | None) -> dict:
    """coin: CoinGecko /coins/{id}; chart: /market_chart; solana: dict with
    mint_info/token_supply/largest_accounts raw results, or None."""
    md = coin.get("market_data") or {}
    price = _f((md.get("current_price") or {}).get("usd"))
    mcap = _f((md.get("market_cap") or {}).get("usd"))
    fdv = _f((md.get("fully_diluted_valuation") or {}).get("usd"))
    vol24 = _f((md.get("total_volume") or {}).get("usd"))
    ath_change = _f((md.get("ath_change_percentage") or {}).get("usd"))
    circ = _f(md.get("circulating_supply"))
    total = _f(md.get("total_supply"))
    max_supply = _f(md.get("max_supply"))
    rank = coin.get("market_cap_rank")
    tickers = coin.get("tickers") or []
    green = sum(1 for t in tickers if t.get("trust_score") == "green")

    metrics = {
        "price_usd": price,
        "market_cap_usd": mcap,
        "fdv_usd": fdv,
        "volume_24h_usd": vol24,
        "volume_to_mcap": (vol24 / mcap) if (vol24 and mcap) else None,
        "fdv_to_mcap": (fdv / mcap) if (fdv and mcap) else None,
        "ath_change_pct": ath_change,
        "change_24h_pct": _f(md.get("price_change_percentage_24h")),
        "change_7d_pct": _f(md.get("price_change_percentage_7d")),
        "change_30d_pct": _f(md.get("price_change_percentage_30d")),
        "circulating_supply": circ,
        "total_supply": total,
        "max_supply": max_supply,
        "circ_pct_of_max": (circ / max_supply * 100) if (circ and max_supply) else None,
        "market_cap_rank": rank,
        "ticker_count": len(tickers),
        "green_trust_tickers": green,
        "categories": coin.get("categories") or [],
        "genesis_date": coin.get("genesis_date"),
        "sentiment_up_pct": _f(coin.get("sentiment_votes_up_percentage")),
    }
    if chart:
        metrics["chart_30d"] = chart_stats(chart)

    sol_metrics = None
    if solana:
        info = ((solana.get("mint_info") or {}).get("value") or {})
        parsed = ((info.get("data") or {}).get("parsed") or {}).get("info") or {}
        supply = ((solana.get("token_supply") or {}).get("value") or {})
        supply_ui = _f(supply.get("uiAmount"))
        sol_metrics = {
            "mint_authority": parsed.get("mintAuthority"),
            "freeze_authority": parsed.get("freezeAuthority"),
            "decimals": parsed.get("decimals"),
            "is_initialized": parsed.get("isInitialized"),
            "supply_ui": supply_ui,
            "owner_program": info.get("owner"),
            **holder_concentration(solana.get("largest_accounts"), supply_ui),
        }
        metrics["solana"] = sol_metrics

    flags = []  # (severity, title, evidence, source_label)

    def flag(sev, title, evidence, source):
        flags.append({"severity": sev, "title": title, "evidence": evidence, "source": source})

    v2m = metrics["volume_to_mcap"]
    if v2m is not None:
        if v2m < 0.01:
            flag("high", "Thin liquidity", f"24h volume is {v2m*100:.2f}% of market cap (<1%)", "coingecko coin")
        elif v2m < 0.05:
            flag("medium", "Modest liquidity", f"24h volume is {v2m*100:.2f}% of market cap (<5%)", "coingecko coin")
        else:
            flag("positive", "Active turnover", f"24h volume is {v2m*100:.1f}% of market cap", "coingecko coin")

    f2m = metrics["fdv_to_mcap"]
    if f2m is not None and f2m > 3:
        flag("high", "Heavy future dilution", f"FDV/market cap = {f2m:.1f}x; most supply is not yet circulating", "coingecko coin")
    elif f2m is not None and f2m > 1.5:
        flag("medium", "Noticeable dilution overhang", f"FDV/market cap = {f2m:.1f}x", "coingecko coin")

    if ath_change is not None and ath_change < -90:
        flag("high", "Deep below all-time high", f"Price is {ath_change:.1f}% from ATH", "coingecko coin")
    elif ath_change is not None and ath_change < -70:
        flag("medium", "Well below all-time high", f"Price is {ath_change:.1f}% from ATH", "coingecko coin")

    if max_supply is None and total is not None:
        flag("medium", "No hard supply cap reported", "CoinGecko reports total supply but no max supply", "coingecko coin")

    trust_known = sum(1 for t in tickers if t.get("trust_score"))
    if tickers and trust_known == 0:
        flag("info", "Exchange trust scores not provided",
             f"CoinGecko returned {len(tickers)} tickers without trust scores", "coingecko coin")
    elif tickers and green == 0:
        flag("high", "No green-trust exchange listings", f"0 of {len(tickers)} tickers have green trust score", "coingecko coin")
    elif tickers and green / len(tickers) < 0.3:
        flag("medium", "Few green-trust listings", f"{green} of {len(tickers)} tickers have green trust score", "coingecko coin")
    elif green:
        flag("positive", "Listed on trusted venues", f"{green} of {len(tickers)} tickers have green trust score", "coingecko coin")

    links = coin.get("links") or {}
    if not any(links.get(k) for k in ("homepage",)):
        flag("medium", "No homepage listed", "CoinGecko links.homepage is empty", "coingecko coin")
    if not (links.get("repos_url") or {}).get("github"):
        flag("low", "No public GitHub repo listed", "CoinGecko links.repos_url.github is empty", "coingecko coin")

    cs = metrics.get("chart_30d") or {}
    dd = cs.get("max_drawdown_pct")
    if dd is not None and dd < -50:
        flag("high", "Severe 30d drawdown", f"Max peak-to-trough drawdown in 30d chart = {dd:.1f}%", "coingecko market_chart 30d")
    elif dd is not None and dd < -30:
        flag("medium", "Large 30d drawdown", f"Max peak-to-trough drawdown in 30d chart = {dd:.1f}%", "coingecko market_chart 30d")

    if sol_metrics:
        if sol_metrics.get("mint_authority"):
            flag("high", "Mint authority still active",
                 "SPL mintAuthority is set; supply can be inflated by that key",
                 "solana mint account")
        else:
            flag("positive", "Mint authority renounced",
                 "SPL mintAuthority is null on-chain", "solana mint account")
        if sol_metrics.get("freeze_authority"):
            flag("medium", "Freeze authority still active",
                 "SPL freezeAuthority is set; holder accounts can be frozen",
                 "solana mint account")
        if solana.get("largest_accounts") is None:
            flag("info", "Holder concentration unavailable",
                 "getTokenLargestAccounts was rate-limited on the public RPC; "
                 "set SOLANA_RPC_URL to a dedicated endpoint to enable it",
                 "solana largest token accounts")
        top10 = sol_metrics.get("top10_pct")
        if top10 is not None:
            if top10 > 50:
                flag("high", "Concentrated holder base",
                     f"Top 10 token accounts hold {top10:.1f}% of supply (note: may include LP/exchange wallets)",
                     "solana largest token accounts")
            elif top10 > 30:
                flag("medium", "Moderately concentrated holders",
                     f"Top 10 token accounts hold {top10:.1f}% of supply (note: may include LP/exchange wallets)",
                     "solana largest token accounts")
            else:
                flag("positive", "Distributed holder base",
                     f"Top 10 token accounts hold {top10:.1f}% of supply",
                     "solana largest token accounts")

    weights = {"high": -18, "medium": -9, "low": -3, "positive": +6, "info": 0}
    score = max(0, min(100, 70 + sum(weights[f["severity"]] for f in flags)))
    verdict = (
        "Lower risk profile" if score >= 75 else
        "Mixed — proceed with caution" if score >= 55 else
        "High risk — deep diligence required" if score >= 35 else
        "Very high risk"
    )
    return {"metrics": metrics, "flags": flags, "score": score, "verdict": verdict}
