from dotenv import load_dotenv
load_dotenv()

import os, asyncio, time

from dexscreener import get_trending_solana, get_paid_orders
from bubblemaps import get_map_clusters, summarize_bundles
from db import (
    already_posted_pair, mark_pair_posted,
    watchlist_add, watchlist_due, watchlist_touch, watchlist_count, watchlist_trim
)
from notify import post_new_token, post_sell_alert
from solana_watch import detect_sells, get_token_supply_info
from risk import classify_bundle, risk_interval_seconds

CHAIN = "solana"

# Timings
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "30"))
SELL_CHECK_SECONDS = int(os.getenv("SELL_CHECK_SECONDS", "60"))
SELL_DROP_THRESHOLD = float(os.getenv("SELL_DROP_THRESHOLD", "0.02"))

# Trending
TRENDING_LIMIT = int(os.getenv("TRENDING_LIMIT", "30"))
REQUIRE_PAID = os.getenv("REQUIRE_PAID_SOCIALS", "1").lower() not in ("0","false","no")
POST_BURST_DELAY_MS = int(os.getenv("POST_BURST_DELAY_MS", "600"))

# Watch
WATCH_MAX = int(os.getenv("WATCH_MAX", "1000"))
WATCH_TOPHOLDERS = int(os.getenv("WATCH_TOPHOLDERS", "20"))

VERBOSE = os.getenv("VERBOSE","1") not in ("0","false","no","")
def log(*args):
    if VERBOSE:
        print(time.strftime("[%H:%M:%S]"), *args, flush=True)

_latest_bundle_share: dict[str, float] = {}

async def process_trending_once():
    log(f"Fetching TRENDING Solana top {TRENDING_LIMIT}…")
    pairs = get_trending_solana(TRENDING_LIMIT)
    log(f"Trending pairs recibidos: {len(pairs)}")

    posts = new_watch = 0
    skips_paid = skips_no_pair = skips_already = skips_other = 0

    for pair in pairs:
        try:
            if str(pair.get("chainId","")).lower() != "solana":
                skips_other += 1; continue

            base = pair.get("baseToken", {}) or {}
            token_address = base.get("address")
            if not token_address:
                skips_other += 1; continue

            if REQUIRE_PAID and get_paid_orders(CHAIN, token_address) != "paid":
                skips_paid += 1; continue

            pair_addr = pair.get("pairAddress")
            if not pair_addr:
                skips_no_pair += 1; continue

            if already_posted_pair(pair_addr):
                skips_already += 1; continue

            # Bubblemaps
            bm = get_map_clusters(CHAIN, token_address)
            bsum = summarize_bundles(bm, min_cluster_size=2)
            total_share = float(bsum.get("total_share", 0.0))
            clusters_count = int(bsum.get("clusters_count", 0))
            holders_flat = list(bsum.get("holders_flat") or [])
            holders_count = int(bsum.get("holders_count", 0))

            # Símbolo y nombre con fallback
            symbol = base.get("symbol","UNKNOWN") or "UNKNOWN"
            name = base.get("name","").strip()
            if not name:
                name = symbol  # fallback si no viene name

            risk_label, risk_emoji = classify_bundle(total_share, holders_count)

            bundle_for_msg = {
                "total_share": total_share,
                "clusters_count": clusters_count,
                "holders_count": holders_count,
            }
            if post_new_token(pair, symbol, name, token_address, bundle_for_msg, risk=(risk_label,risk_emoji)):
                posts += 1
                mark_pair_posted(pair_addr)

            if POST_BURST_DELAY_MS > 0:
                await asyncio.sleep(POST_BURST_DELAY_MS/1000)

            interval = risk_interval_seconds(risk_label)
            if interval > 0 and holders_flat:
                if watchlist_count() < WATCH_MAX:
                    watchlist_add(token_address, risk_label, interval, holders_flat[:WATCH_TOPHOLDERS], symbol, name)
                    new_watch += 1
                    _latest_bundle_share[token_address] = total_share

        except Exception as e:
            skips_other += 1
            log("Post error:", repr(e))

    removed = watchlist_trim(WATCH_MAX)
    if removed:
        log(f"Watchlist trim: eliminados {removed} por límite {WATCH_MAX}")

    log(f"Trending: Posts enviados: {posts} | nuevos watch: {new_watch} | "
        f"skips -> paid:{skips_paid} noPair:{skips_no_pair} already:{skips_already} other:{skips_other}")

async def sell_check_once():
    due = watchlist_due(max_items=500)
    log(f"Sell check: {len(due)} tokens vencidos para revisión (de {watchlist_count()} en watchlist)")
    for item in due:
        token = item.get("tokenAddress")
        holders = item.get("holders") or []
        symbol = item.get("symbol","")
        name = item.get("name","")
        if not name:
            name = symbol
        bundle_total_share = _latest_bundle_share.get(token)

        log(f"  - {symbol} {name} mint={token} | holders_tracked={len(holders)} | threshold={SELL_DROP_THRESHOLD*100:.2f}%")

        if holders:
            def _cb(event, sym=symbol, nm=name, bshare=bundle_total_share):
                supply, decimals = get_token_supply_info(event["tokenMint"])
                post_sell_alert(
                    token_mint=event["tokenMint"],
                    holder=event["holder"],
                    drop_pct=event["drop"],
                    symbol=sym,
                    name=nm,
                    sold_int=event.get("sold"),
                    supply_int=supply,
                    decimals=decimals,
                    bundle_total_share=bshare
                )
            detect_sells(token, holders, percent_drop_threshold=SELL_DROP_THRESHOLD, cb=_cb)
        watchlist_touch(token)

async def poll_loop():
    await process_trending_once()
    while True:
        await asyncio.sleep(POLL_SECONDS)
        try:
            await process_trending_once()
        except Exception as e:
            log("Error en trending loop:", repr(e))

async def sell_loop_runner():
    while True:
        await asyncio.sleep(SELL_CHECK_SECONDS)
        try:
            await sell_check_once()
        except Exception as e:
            log("Error en sell_check:", repr(e))

async def main():
    t1 = asyncio.create_task(poll_loop())
    t2 = asyncio.create_task(sell_loop_runner())
    await asyncio.gather(t1, t2)

if __name__ == "__main__":
    print("Starting watcher (TRENDING + TOTAL BUNDLE + WATCH)…")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopping…")
