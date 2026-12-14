# tokendd — Token Due-Diligence Agent

Input a **ticker, name, or Solana mint address**; get a **traceable
due-diligence memo**: a 0–100 risk score where every flag shows the metric
that triggered it and the exact source it came from, plus a provenance
section listing every API call so any reader can re-derive every number.

Built for the Superteam **Long Tail** bounty (CoinGecko data). The
long-tail problem: thousands of small-cap tokens, no analyst coverage.
tokendd screens that universe for real turnover, then deep-dives one
token at a time with market data *and* on-chain evidence.

## Screenshots

![tokendd memo BONK — live run](docs/screenshots/memo-bonk.svg)

![Evidence-linked risk flags](docs/screenshots/flags.svg)

![Long-tail screen](docs/screenshots/screen.svg)

## How it works

```
query ──► resolve ──► fetch evidence ──► deterministic analysis ──► memo
          │             │                                        (Markdown/JSON)
          │             ├─ CoinGecko: search / coin / 30d market_chart
          │             └─ Solana RPC: mint account, supply, largest holders
          └─ ticker/name → CoinGecko /search (exact symbol, best rank)
             Solana mint → CoinGecko contract lookup + on-chain checks
```

- **No black box.** Scoring is fixed rules with published weights
  (start 70; high −18, medium −9, low −3, positive +6, info 0).
  Same inputs → same memo. No LLM in the loop.
- **Evidence-linked flags.** Liquidity (volume/market-cap), dilution
  (FDV/market-cap), ATH drawdown, 30d drawdown/volatility, exchange
  trust, missing homepage/repo — each flag cites its value and source.
- **Graceful degradation.** If a data source is unavailable (e.g. the
  public Solana RPC rate-limits `getTokenLargestAccounts`), the memo
  says so explicitly as an `info` flag instead of silently omitting it.

## CoinGecko usage

All market data comes from the CoinGecko API:

| Endpoint | Used for |
|---|---|
| `GET /search?query=` | resolve ticker/name → coin id |
| `GET /coins/solana/contract/{mint}` | resolve Solana mint → coin id |
| `GET /coins/{id}` | price, market cap, FDV, volume, supply, ATH, tickers, links, platforms |
| `GET /coins/{id}/market_chart?days=30` | 30d change, max drawdown, volatility |
| `GET /coins/markets` | long-tail screen (small cap + real turnover) |

Authentication: set `COINGECKO_API_KEY` and the client calls
`pro-api.coingecko.com` with the `x-cg-pro-api-key` header. (In the
author's Muse workspace it can alternatively route through a local
connector helper via `COINGECKO_HELPER`, which injects the credential
from secure storage — the key value never appears in code, config, or
logs either way.)

## Solana usage

On-chain checks run over **read-only Solana JSON-RPC**
(`SOLANA_RPC_URL`, default `https://api.mainnet-beta.solana.com`):

| RPC method | Check |
|---|---|
| `getAccountInfo` (jsonParsed) | mint authority / freeze authority still active? decimals, initialized |
| `getTokenSupply` | on-chain supply vs. CoinGecko-reported supply |
| `getTokenLargestAccounts` | holder concentration (top 1/10/20 % of supply) |

**No wallet is connected, nothing is signed, no transaction is ever
sent.** The Solana integration is purely reading public chain state —
which is exactly what due diligence needs: e.g. a live `mintAuthority`
means supply can be inflated by one key, regardless of what marketing
pages claim. Note the public RPC rate-limits
`getTokenLargestAccounts`; point `SOLANA_RPC_URL` at a dedicated
endpoint to enable holder concentration reliably.

## Run it

Zero dependencies — Python 3.10+ standard library only.

```bash
export COINGECKO_API_KEY=...          # your CoinGecko Analyst/Pro key
python3 app.py memo BONK              # ticker
python3 app.py memo DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263   # mint
python3 app.py memo JUP -o jup.md     # write memo to file
python3 app.py memo BONK --json       # machine-readable
python3 app.py screen                 # long-tail screen (mcap ≤ $50M, vol ≥ $100K)
python3 app.py serve --port 8765      # web UI at http://127.0.0.1:8765
python3 tests/test_analyze.py         # offline unit tests
```

## Example output

See [`examples/sample-memo-bonk.md`](examples/sample-memo-bonk.md) —
generated live on 2026-12-13: BONK scored **52/100** (price $0.0000019,
market cap $167.28M, −96.7% from ATH, 30d max drawdown −40.2%, mint
authority renounced on-chain, active 5.9% daily turnover), with full
provenance. [`examples/screen-sample.json`](examples/screen-sample.json)
shows a long-tail screen run (93 candidates under $50M mcap with
≥$100K daily volume, ranked by turnover).

## Layout

```
app.py               CLI + local web UI / JSON API
tokendd/clients.py   CoinGecko + Solana RPC clients (provenance-tracking)
tokendd/agent.py     pipeline: resolve → fetch → analyze → memo; screen
tokendd/analyze.py   deterministic flags + scoring
tokendd/memo.py      Markdown memo renderer
web/index.html       single-page UI
tests/               offline unit tests
examples/            live-generated sample memo + screen output
```

## Attribution

Market data is **Powered by [CoinGecko](https://www.coingecko.com)**
(CoinGecko API). On-chain data comes from public Solana JSON-RPC.

## Disclaimer

Research tooling, not financial advice. Scores summarize public data at
retrieval time; always read the flags and provenance before acting.
