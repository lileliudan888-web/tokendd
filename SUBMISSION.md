# Long Tail 提交表内容 + 规则核对清单（tokendd）

截止：2026-12-16 06:59 曼谷。最终提交由用户确认，不代交。

## 提交字段（可直接填入）

- **Project name**: tokendd — Token Due-Diligence Agent
- **Tagline**: Input a ticker, name, or Solana mint; get a traceable due-diligence memo where every risk flag cites its metric and source.
- **GitHub repo**: https://github.com/lileliudan888-web/tokendd
- **Demo video**: https://youtu.be/j3U8FJYyeJg （YouTube 公开，≤3 分钟）
- **Team X account**: ⚠️ 待用户确认（未知，未编造）

### Description
tokendd is a token due-diligence agent for the long tail: thousands of small-cap tokens with no analyst coverage. It screens that universe for real turnover, then deep-dives one token at a time, combining CoinGecko market data with Solana on-chain evidence into a 0–100 risk memo. Scoring is deterministic fixed rules with published weights — no black box, no LLM in the loop — and every flag shows the metric that triggered it and the exact source, plus a provenance section listing every API call so any reader can re-derive every number. Interfaces: CLI (`memo`, `screen`, `serve`), local web UI and JSON API. Zero dependencies, Python standard library only.

### CoinGecko API usage (core market data)
All market data comes from the CoinGecko API (Analyst key, `x-cg-pro-api-key` header, pro-api.coingecko.com):
- `GET /search?query=` — resolve ticker/name to coin id
- `GET /coins/solana/contract/{mint}` — resolve Solana mint address to coin id
- `GET /coins/{id}` — price, market cap, FDV, volume, supply, ATH, tickers, links, platforms
- `GET /coins/{id}/market_chart?days=30` — 30d change, max drawdown, volatility
- `GET /coins/markets` — long-tail screen (market cap ≤ $50M, daily volume ≥ $100K)

### Solana usage (on-chain evidence)
Read-only Solana JSON-RPC (`SOLANA_RPC_URL`, default public mainnet-beta):
- `getAccountInfo` (jsonParsed) — mint authority / freeze authority still active, decimals, initialized
- `getTokenSupply` — on-chain supply vs CoinGecko-reported supply
- `getTokenLargestAccounts` — holder concentration (top 1/10/20 % of supply); rate-limited on public RPC, memo marks it info-unavailable instead of omitting silently
No wallet connected, nothing signed, no transaction ever sent.

### Live example
BONK memo generated live 2026-12-13: 52/100, price $0.00000189, market cap $166.25M, −96.8% from ATH, 30d max drawdown −40.2%, daily turnover 6.23%, mint/freeze authority renounced on-chain. Screen run found 93 candidates (mcap ≤ $50M, volume ≥ $100K).

## 规则核对清单

- [x] CoinGecko 数据为产品核心（五端点，见上，对应 tokendd/clients.py 真实实现）
- [x] 真用 Solana 链上数据（getAccountInfo/getTokenSupply/getTokenLargestAccounts 只读 RPC，实跑验证 BONK mint/freeze renounced）
- [x] 无钱包连接/签名/交易（纯只读，README 明示）
- [x] 代码无密钥（grep 核查：仅 env var 名，无 key 值；.gitignore 排除 demo 外文件见仓库）
- [x] 单元测试 4/4 PASS
- [x] 演示视频 ≤3 分钟（本地 demo/tokendd-demo.mp4）
- [x] 公开 GitHub 仓库可打开（https://github.com/lileliudan888-web/tokendd）
- [x] 视频 YouTube 公开链接（https://youtu.be/j3U8FJYyeJg）
- [ ] 团队 X 账号名（待用户确认）
- [ ] 最终提交（用户确认后交，截止 2026-12-16 06:59 曼谷）
