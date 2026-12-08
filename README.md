# SolTreasury Radar

Corporate Solana treasury analytics combining public company filings, historical SOL price action, and verified Solana onchain DEX liquidity depth.

- **Live Dashboard:** [h30h30.github.io/sol-treasury-radar](https://h30h30.github.io/sol-treasury-radar/)
- **Demo Video (1:49):** [Watch Demo Video](https://drive.google.com/file/d/1fmJNZVgsXipIU-V1nuwKLlvsbMF4lr_t/view)
- **Track:** Analytics (CoinGecko API x Superteam Hackathon)

---

## Who This Is For

Built for crypto analysts, journalists, researchers, and Solana market participants who want verifiable time-series insights on corporate SOL treasuries—where companies actually bought, how far they are from breakeven, which multi-asset treasuries are rotating into or out of SOL, and how corporate balances compare to real Solana spot liquidity.

## What It Shows

- **On-Demand Live Market Sync (`Sync Live`):** One-click header refresh that pulls live SOL spot price, 24h global volume, multi-asset valuations, and verified Solana DEX pool depth directly from CoinGecko & GeckoTerminal public APIs (zero exposed keys) and recalculates all KPIs, breakeven PnL, and exit ratios in real time.
- **Automated Treasury Brief:** Plain-English summary generated directly from filings, highlighting concentration, breakeven status, and the largest 90-day corporate buys and full exits (each linked to its source disclosure).
- **Where They Bought (Price vs Filings):** Maps 148+ disclosed SOL buys and sells onto daily SOL price history. Includes single-company filtering with estimated breakeven lines and a toggle between **Market Curve** (filing-date close) and **Disclosed Entry** (flagging >35% OTC/batch reporting divergences).
- **Accumulation & Adoption Over Time:** 910-day cumulative corporate SOL stack split by **Pure-Play (>=90% SOL)** vs **Multi-Asset (<90% SOL)** treasuries, overlaid with active company count (tracking peaks and full exits like SkyAI).
- **Breakeven Stress-Test & mNAV Spread:** Interactive SOL price slider ($15-$350) simulating portfolio value and PnL across disclosed cost-basis companies, plus a horizontal mNAV chart with a `1.0x Par` reference line and outlier control.
- **Exit Liquidity (Global Volume + Solana Onchain DEX Depth):** Contrasts realistic global exit time (days to unwind at 10% of global CEX+DEX daily volume) against verified Solana onchain **SOL / Stablecoins** pool depth.
- **Multi-Asset Rotation & Unified Filing Tape:** Historical SOL portfolio weight for multi-asset treasuries, slide-over company drawers, unified searchable filing tape with `Verify` links, **Download Chart (PNG)** on every visual, and **Download CSV** on tables.

---

## Screenshots

**Dashboard Overview & Automated Treasury Brief**

![Dashboard Overview](screenshots/overview.png)

<br />

**Where They Bought (Price vs Filings)**

![Where They Bought](screenshots/where-they-bought.png)

<br />

**Breakeven Stress-Test & mNAV Spread**

![Stress Test and mNAV](screenshots/stress-mnav.png)

<br />

**Exit Liquidity & Verified Solana DEX Pools**

![Exit Liquidity and Solana DEX Pools](screenshots/exit-dex.png)

---

## How CoinGecko API Is Used

All corporate filing and historical data is pulled via Python (`build_snapshot.py`) from the **CoinGecko Analyst API** (`pro-api.coingecko.com/api/v3`) and refreshed automatically twice daily via GitHub Actions into `snapshot.json`. No private API key is ever exposed to the browser.

| Endpoint | Purpose |
| :--- | :--- |
| `GET /companies/public_treasury/solana` | Master list of public companies holding SOL, total holdings, USD value, and market-cap dominance |
| `GET /governments/public_treasury/solana` | Verifies government SOL treasury holdings (currently 0) |
| `GET /entities/list` | Paginated entity directory to map company tickers/names to `entity_id` |
| `GET /public_treasury/{entity_id}` | Multi-asset portfolio breakdown, SOL weight %, `m_nav`, disclosed cost basis, and metadata |
| `GET /public_treasury/{entity_id}/{coin_id}/holding_chart?days=max` | Full historical daily holdings and USD valuation (Analyst plan) for aggregate timelines and multi-asset rotation |
| `GET /public_treasury/{entity_id}/transaction_history` | Auditable buy/sell filings with net changes, post-trade balances, disclosed entry prices, and official `source_url` links |
| `GET /coins/solana/market_chart?vs_currency=usd&days=max&interval=daily` | Daily SOL price history and global 24h trading volume |
| `GET /onchain/networks/solana/tokens/{wsol_mint}/pools` | Live Solana onchain DEX pools for WSOL liquidity benchmarking |

### Data Integrity & Methodology
- **Hybrid Snapshot + On-Demand Live Sync:** The dashboard loads instantly from the committed `snapshot.json` (zero latency, runs without a key), automatically regenerated twice daily (`06:00` and `18:00` UTC) via GitHub Actions using the CoinGecko Analyst API. Clicking **`Sync Live`** in the header fetches live spot prices, 24h volume, and verified Solana DEX pool reserves client-side via CoinGecko & GeckoTerminal public APIs without exposing any keys.
- **No Fabricated Numbers:** Companies that do not disclose cost basis or `m_nav` (returned as `0.0` or `null` by the API) are explicitly marked **Undisclosed** and never estimated.
- **Estimated Breakeven Formula:** `disclosed_total_entry_cost_usd / current_sol_holdings` (labeled as estimated because partial sales can shift realized cost basis).
- **Entity Classification:** Active Pure-Play (`>=90%` SOL weight), Active Multi-Asset (`<90%` SOL weight), and Exited (`0 SOL` currently held).

---

## How Solana Is Used

- **Verified Onchain Pool Filtering:** Queries Solana onchain pools for wrapped SOL (`So11111111111111111111111111111111111111112`) and strictly filters by canonical SPL mint addresses (`USDC: EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v` and `USDT: Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB`) to strip spoofed high-reserve meme pools.
- **Corporate vs Onchain Liquidity Benchmark:** Benchmarks total corporate SOL value against real spot reserves across Orca, Raydium, Meteora, PumpSwap, PancakeSwap Solana, and HumidiFi, with direct verification links to each pool on GeckoTerminal.

---

## Run Locally

### Option 1: Instant Run (No API Key Required)
The repository includes the latest `snapshot.json`, so judges can run the dashboard immediately:

```bash
git clone [https://github.com/h30h30/sol-treasury-radar.git](https://github.com/h30h30/sol-treasury-radar.git)
cd sol-treasury-radar
python -m http.server 8000
```

Open `http://localhost:8000` in your browser.

### Option 2: Refresh Snapshot with Your Own CoinGecko Analyst API Key
Copy `.env.example` as a reference and set your key as an environment variable (Python 3.9+ standard library only—no `pip install` needed):

**Windows (PowerShell):**
```powershell
$env:COINGECKO_API_KEY="CG-your-key-here"
python build_snapshot.py
python -m http.server 8000
```

**macOS / Linux:**
```bash
COINGECKO_API_KEY="CG-your-key-here" python3 build_snapshot.py
python3 -m http.server 8000
```

---

## Attribution & Disclaimer

- **Data powered by [CoinGecko API](https://www.coingecko.com/en/api).**
- Informational market analytics only — not financial or investment advice.
- Built by [@h355i](https://x.com/h355i) ([Telegram](https://t.me/h355i) | [Link3](https://link3.to/JMp7ahBv)).