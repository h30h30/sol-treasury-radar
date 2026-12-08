import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://pro-api.coingecko.com/api/v3"
API_KEY = os.getenv("COINGECKO_API_KEY")

if not API_KEY:
    print("ERROR: Set COINGECKO_API_KEY first.")
    sys.exit(1)

WSOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
VALID_STABLES = {USDC_MINT, USDT_MINT}


def fetch(path: str):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(
        url,
        headers={
            "x-cg-pro-api-key": API_KEY,
            "accept": "application/json",
            "user-agent": "SolTreasuryRadar/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", errors="replace")}
    except Exception as e:
        return 0, {"error": str(e)}


def clean_positive(val):
    if val is None:
        return None
    try:
        f = float(val)
        return f if f > 0 else None
    except (ValueError, TypeError):
        return None


def norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def load_all_entities():
    all_entities = []
    page = 1
    while page <= 15:
        status, data = fetch(f"/entities/list?per_page=250&page={page}")
        if status != 200 or not isinstance(data, list) or len(data) == 0:
            break
        all_entities.extend(data)
        if len(data) < 250:
            break
        page += 1
        time.sleep(0.15)
    return all_entities


def fetch_verified_sol_dex_pools():
    verified = []
    seen = set()
    for page in range(1, 4):
        status, data = fetch(f"/onchain/networks/solana/tokens/{WSOL_MINT}/pools?page={page}")
        if status != 200:
            break
        for pool in data.get("data", []):
            pool_id = pool.get("id")
            if pool_id in seen:
                continue
            rels = pool.get("relationships", {})
            base_id = (rels.get("base_token", {}).get("data", {}).get("id") or "").replace("solana_", "")
            quote_id = (rels.get("quote_token", {}).get("data", {}).get("id") or "").replace("solana_", "")
            pair_mints = {base_id, quote_id}

            # فقط استخرهایی که یک طرفشان WSOL و طرف دیگرشان USDC یا USDT واقعی باشد
            if WSOL_MINT in pair_mints and (pair_mints & VALID_STABLES):
                attrs = pool.get("attributes", {})
                reserve = float(attrs.get("reserve_in_usd") or 0)
                vol_24h = float((attrs.get("volume_usd") or {}).get("h24") or 0)
                dex_id = (rels.get("dex", {}).get("data", {}).get("id") or "unknown")
                if reserve > 100_000:
                    seen.add(pool_id)
                    verified.append({
                        "pool_address": attrs.get("address"),
                        "name": attrs.get("name"),
                        "dex": dex_id,
                        "reserve_usd": round(reserve, 2),
                        "volume_24h_usd": round(vol_24h, 2),
                    })
        time.sleep(0.15)
    verified.sort(key=lambda x: x["reserve_usd"], reverse=True)
    return verified


def build_daily_aggregates(companies_data):
    # تجمیع روزانه کل SOL و تعداد شرکت‌های فعال در هر روز
    all_dates = set()
    per_company_maps = []

    for c in companies_data:
        pts = c.get("sol_holding_chart", [])
        if not pts:
            continue
        day_map = {}
        for ts_ms, amt in pts:
            day = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            day_map[day] = float(amt or 0)
            all_dates.add(day)
        per_company_maps.append({
            "id": c["id"],
            "is_pure_sol": c["is_pure_sol"],
            "map": day_map,
            "sorted_days": sorted(day_map.keys()),
        })

    timeline = []
    last_known = {item["id"]: 0.0 for item in per_company_maps}

    for day in sorted(all_dates):
        total_sol = 0.0
        pure_sol = 0.0
        multi_sol = 0.0
        active_count = 0

        for item in per_company_maps:
            cid = item["id"]
            if day in item["map"]:
                last_known[cid] = item["map"][day]
            val = last_known[cid]
            if val > 0:
                total_sol += val
                active_count += 1
                if item["is_pure_sol"]:
                    pure_sol += val
                else:
                    multi_sol += val

        timeline.append({
            "date": day,
            "total_sol": round(total_sol, 2),
            "pure_play_sol": round(pure_sol, 2),
            "multi_asset_sol": round(multi_sol, 2),
            "active_companies": active_count,
        })
    return timeline


def main():
    print("1/6 Fetching Solana public companies...")
    st_comp, comp_data = fetch("/companies/public_treasury/solana")
    if st_comp != 200:
        print("Failed to fetch companies:", comp_data)
        sys.exit(1)

    print("2/6 Checking governments holding Solana...")
    st_gov, gov_data = fetch("/governments/public_treasury/solana")
    gov_list = gov_data.get("governments", []) if st_gov == 200 and isinstance(gov_data, dict) else []

    print("3/6 Loading full entities index to map entity IDs...")
    entities = load_all_entities()
    by_symbol = {e.get("symbol", "").upper(): e["id"] for e in entities if e.get("symbol")}
    by_name = {norm(e.get("name", "")): e["id"] for e in entities if e.get("name")}
    print(f"    Loaded {len(entities)} entities.")

    print("4/6 Fetching SOL price & volume history (daily)...")
    st_sol, sol_chart = fetch("/coins/solana/market_chart?vs_currency=usd&days=max&interval=daily")
    sol_prices = []
    latest_sol_price = 0.0
    latest_sol_volume = 0.0
    if st_sol == 200:
        prices_raw = sol_chart.get("prices", [])
        vols_raw = sol_chart.get("total_volumes", [])
        vol_by_day = {
            datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d"): v
            for ts, v in vols_raw
        }
        for ts, p in prices_raw:
            day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            if day >= "2024-01-01":
                sol_prices.append({
                    "date": day,
                    "price": round(float(p), 4),
                    "volume_usd": round(float(vol_by_day.get(day, 0)), 2),
                })
        if prices_raw:
            latest_sol_price = float(prices_raw[-1][1])
        if vols_raw:
            latest_sol_volume = float(vols_raw[-1][1])

    print("5/6 Fetching verified Solana DEX pools (SOL/USDC & SOL/USDT)...")
    dex_pools = fetch_verified_sol_dex_pools()
    total_dex_liquidity_usd = round(sum(p["reserve_usd"] for p in dex_pools), 2)
    total_dex_volume_24h_usd = round(sum(p["volume_24h_usd"] for p in dex_pools), 2)

    print("6/6 Fetching detailed treasury profile, charts & transactions for each company...")
    raw_companies = comp_data.get("companies", [])
    companies_out = []
    all_transactions = []
    unmatched = []

    for idx, c in enumerate(raw_companies, 1):
        sym = (c.get("symbol") or "").upper()
        name = c.get("name") or ""
        eid = by_symbol.get(sym) or by_name.get(norm(name))

        sol_holdings = float(c.get("total_holdings") or 0)
        entry_val = clean_positive(c.get("total_entry_value_usd"))
        current_val = float(c.get("total_current_value_usd") or 0)
        avg_cost = round(entry_val / sol_holdings, 2) if (entry_val and sol_holdings > 0) else None

        record = {
            "id": eid or norm(name),
            "entity_matched": bool(eid),
            "name": name,
            "symbol": sym,
            "country": c.get("country"),
            "sol_holdings": sol_holdings,
            "sol_current_value_usd": round(current_val, 2),
            "sol_total_cost_usd": round(entry_val, 2) if entry_val else None,
            "sol_avg_entry_usd": avg_cost,
            "pct_of_sol_supply": c.get("percentage_of_total_supply"),
            "m_nav": None,
            "total_treasury_value_usd": round(current_val, 2),
            "sol_share_pct": 100.0,
            "is_pure_sol": True,
            "holdings_breakdown": [],
            "website_url": None,
            "twitter": None,
            "sol_holding_chart": [],
            "other_holdings_charts": {},
            "tx_count": 0,
        }

        if not eid:
            unmatched.append(f"{name} ({sym})")
            companies_out.append(record)
            continue

        print(f"    [{idx}/{len(raw_companies)}] {name} -> {eid}")

        # جزئیات پورتفولیو و mNAV
        st_ent, ent_data = fetch(f"/public_treasury/{eid}")
        if st_ent == 200 and isinstance(ent_data, dict):
            record["m_nav"] = clean_positive(ent_data.get("m_nav"))
            record["website_url"] = ent_data.get("website_url")
            record["twitter"] = ent_data.get("twitter_screen_name")
            if ent_data.get("total_treasury_value_usd"):
                record["total_treasury_value_usd"] = round(float(ent_data["total_treasury_value_usd"]), 2)

            holdings = ent_data.get("holdings", [])
            breakdown = []
            for h in holdings:
                coin_id = h.get("coin_id")
                pct = float(h.get("entity_value_usd_percentage") or 0)
                breakdown.append({
                    "coin_id": coin_id,
                    "amount": float(h.get("amount") or 0),
                    "current_value_usd": round(float(h.get("current_value_usd") or 0), 2),
                    "share_pct": round(pct, 2),
                    "total_cost_usd": clean_positive(h.get("total_entry_value_usd")),
                    "avg_entry_usd": clean_positive(h.get("average_entry_value_usd")),
                    "amount_per_share": clean_positive(h.get("amount_per_share")),
                })
                if coin_id == "solana":
                    record["sol_share_pct"] = round(pct, 2)
                    if not record["sol_avg_entry_usd"] and clean_positive(h.get("average_entry_value_usd")):
                        record["sol_avg_entry_usd"] = round(clean_positive(h.get("average_entry_value_usd")), 2)

            record["holdings_breakdown"] = breakdown
            record["is_pure_sol"] = (len(breakdown) <= 1) or (record["sol_share_pct"] >= 98.0)

        time.sleep(0.15)

        # چارت تاریخی SOL
        st_hc, hc_data = fetch(f"/public_treasury/{eid}/solana/holding_chart?days=max&include_empty_intervals=true")
        if st_hc == 200 and isinstance(hc_data, dict):
            record["sol_holding_chart"] = hc_data.get("holdings", [])
            record["sol_usd_chart"] = hc_data.get("holding_value_in_usd", [])

        time.sleep(0.15)

        # اگر شرکت چنددارایی است، چارت دلاری دارایی‌های دیگر را هم می‌گیریم برای تحلیل سهم SOL در طول زمان
        if not record["is_pure_sol"]:
            for h in record["holdings_breakdown"]:
                cid_other = h["coin_id"]
                if cid_other and cid_other != "solana":
                    st_ohc, ohc_data = fetch(f"/public_treasury/{eid}/{cid_other}/holding_chart?days=max&include_empty_intervals=true")
                    if st_ohc == 200 and isinstance(ohc_data, dict):
                        record["other_holdings_charts"][cid_other] = ohc_data.get("holding_value_in_usd", [])
                    time.sleep(0.15)

        # تاریخچه تراکنش‌ها
        st_tx, tx_data = fetch(f"/public_treasury/{eid}/transaction_history?per_page=100&page=1")
        if st_tx == 200 and isinstance(tx_data, dict):
            txs = tx_data.get("transactions", [])
            record["tx_count"] = len(txs)
            for tx in txs:
                ts = tx.get("date")
                day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d") if ts else None
                all_transactions.append({
                    "company_id": eid,
                    "company_name": name,
                    "symbol": sym,
                    "date": day,
                    "timestamp_ms": ts,
                    "coin_id": tx.get("coin_id"),
                    "type": tx.get("type"),
                    "net_change": float(tx.get("holding_net_change") or 0),
                    "balance_after": float(tx.get("holding_balance") or 0),
                    "value_usd": clean_positive(tx.get("transaction_value_usd")),
                    "avg_entry_usd": clean_positive(tx.get("average_entry_value_usd")),
                    "source_url": tx.get("source_url"),
                })

        time.sleep(0.15)
        companies_out.append(record)

    all_transactions.sort(key=lambda x: x.get("timestamp_ms") or 0, reverse=True)
    aggregate_timeline = build_daily_aggregates(companies_out)

    snapshot = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_sol_holdings": comp_data.get("total_holdings"),
            "total_value_usd": comp_data.get("total_value_usd"),
            "market_cap_dominance_pct": comp_data.get("market_cap_dominance"),
            "companies_count": len(companies_out),
            "governments_count": len(gov_list),
            "pure_play_count": sum(1 for c in companies_out if c["is_pure_sol"]),
            "multi_asset_count": sum(1 for c in companies_out if not c["is_pure_sol"]),
            "disclosed_cost_count": sum(1 for c in companies_out if c["sol_avg_entry_usd"] is not None),
            "latest_sol_price_usd": round(latest_sol_price, 4),
            "sol_daily_volume_usd": round(latest_sol_volume, 2),
            "verified_dex_liquidity_usd": total_dex_liquidity_usd,
            "verified_dex_volume_24h_usd": total_dex_volume_24h_usd,
        },
        "governments": gov_list,
        "companies": companies_out,
        "aggregate_timeline": aggregate_timeline,
        "transactions": all_transactions,
        "sol_price_history": sol_prices,
        "solana_dex_pools": dex_pools[:15],
    }

    with open("snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    print("\n================ DONE ================")
    print(f"Companies fetched: {len(companies_out)} (Pure-Play: {snapshot['summary']['pure_play_count']} | Multi-Asset: {snapshot['summary']['multi_asset_count']})")
    print(f"Governments holding SOL: {len(gov_list)}")
    print(f"Disclosed cost basis: {snapshot['summary']['disclosed_cost_count']} / {len(companies_out)}")
    print(f"Total transactions collected: {len(all_transactions)} (SOL only: {sum(1 for t in all_transactions if t['coin_id'] == 'solana')})")
    print(f"Aggregate timeline days: {len(aggregate_timeline)}")
    print(f"Verified SOL/USDC+USDT DEX liquidity: ${total_dex_liquidity_usd:,.0f} across {len(dex_pools)} pools")
    if unmatched:
        print("Unmatched companies (need manual ID check):", unmatched)
    print("Saved -> snapshot.json")


if __name__ == "__main__":
    main()
