# dextools_hotpairs_and_nitro.py
import os
import time
import requests
from typing import List, Dict, Any, Optional

DEXTOOLS_API = "https://api.dextools.io"
API_KEY = os.getenv("DEXTOOLS_API_KEY")  # <- export DEXTOOLS_API_KEY="your_key"

HEADERS = {
    "Accept": "application/json",
    "X-API-Key": API_KEY or "",
    "User-Agent": "relo-tools/1.0",
    "Connection": "close",
}

def _get(path: str, params: Optional[dict] = None, retries: int = 3, backoff: float = 0.8) -> Any:
    """Generic GET with simple 429/5xx retry."""
    url = f"{DEXTOOLS_API}{path}"
    for attempt in range(1, retries + 1):
        r = requests.get(url, headers=HEADERS, params=params, timeout=20)
        if r.status_code == 429 and attempt < retries:
            time.sleep(backoff * attempt); continue
        if 500 <= r.status_code < 600 and attempt < retries:
            time.sleep(backoff * attempt); continue
        r.raise_for_status()
        return r.json()
    return None

def get_hot_pairs(chain: str = "solana", page: int = 1, page_size: int = 50) -> List[Dict[str, Any]]:
    """
    DEXTools v2 HOT PAIRS (a.k.a. hot pools) for a chain.
    Endpoint: /v2/ranking/{chain}/hotpools
    """
    data = _get(f"/v2/ranking/{chain}/hotpools", params={"page": page, "pageSize": page_size}) or {}
    items = data.get("data") or data.get("items") or data  # accommodate minor schema diffs
    return items if isinstance(items, list) else []

def get_token_race(chain: str = "solana", page: int = 1, page_size: int = 50) -> List[Dict[str, Any]]:
    """
    DEXTools Token Race (Nitros leaderboard) for a chain, if exposed on your plan.
    Common path used by v2 docs/clients: /v2/ranking/{chain}/tokenrace
    Fallback: empty list if endpoint not enabled/404.
    """
    try:
        data = _get(f"/v2/ranking/{chain}/tokenrace", params={"page": page, "pageSize": page_size})
        if not data:
            return []
        items = data.get("data") or data.get("items") or data
        return items if isinstance(items, list) else []
    except requests.HTTPError as e:
        if getattr(e.response, "status_code", None) in (403, 404):
            return []
        raise

def summarize_pair(p: Dict[str, Any]) -> Dict[str, Any]:
    """Extract the essentials from a pool/pair record."""
    chain = p.get("chainId") or p.get("chain") or ""
    dex = (p.get("dex") or {}).get("name") if isinstance(p.get("dex"), dict) else p.get("dex")
    pa = p.get("address") or p.get("poolAddress") or p.get("pairAddress") or ""
    base = (p.get("baseToken") or {}).get("symbol") if isinstance(p.get("baseToken"), dict) else p.get("baseToken")
    quote = (p.get("quoteToken") or {}).get("symbol") if isinstance(p.get("quoteToken"), dict) else p.get("quoteToken")
    liq = (p.get("liquidity") or {}).get("usd") if isinstance(p.get("liquidity"), dict) else p.get("liquidity")
    vol24 = (p.get("volume") or {}).get("h24") if isinstance(p.get("volume"), dict) else p.get("volume24hUsd")
    txns = 0
    if isinstance(p.get("txns"), dict) and isinstance(p["txns"].get("h24"), dict):
        h24 = p["txns"]["h24"]; txns = int(h24.get("buys", 0)) + int(h24.get("sells", 0))
    return {
        "chain": chain, "dex": dex, "pair": pa, "base": base, "quote": quote,
        "liquidity_usd": liq, "volume24h_usd": vol24, "txns24h": txns
    }

def index_nitro_by_tokenrace(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """
    Build a quick index from Token Race rows keyed by token address or pair.
    The schema can vary; we try common fields like tokenAddress/pairAddress.
    """
    idx = {}
    for it in items:
        key = it.get("tokenAddress") or it.get("pairAddress") or it.get("address")
        if key:
            idx[key.lower()] = {
                "nitros": it.get("nitros") or it.get("score") or it.get("points"),
                "rank": it.get("rank") or it.get("position"),
                "lastNitro": it.get("lastNitro") or it.get("lastUpdate"),
                "label": it.get("tokenSymbol") or it.get("symbol") or it.get("name"),
            }
    return idx

def main(chain: str = "solana", limit: int = 30):
    if not API_KEY:
        raise SystemExit("Set DEXTOOLS_API_KEY env var with your API key")
    hot = get_hot_pairs(chain=chain, page=1, page_size=limit)
    race = get_token_race(chain=chain, page=1, page_size=200)  # grab a larger page to match pairs
    race_index = index_nitro_by_tokenrace(race)

    rows = []
    for p in hot[:limit]:
        s = summarize_pair(p)
        # Try to match by pair address first, then by base token address if present
        pair_addr = (p.get("pairAddress") or p.get("poolAddress") or p.get("address") or "").lower()
        base_addr = (p.get("baseToken") or {}).get("address") if isinstance(p.get("baseToken"), dict) else None
        base_addr = (base_addr or "").lower()
        nitro = race_index.get(pair_addr) or race_index.get(base_addr) or {}
        s.update({
            "nitros": nitro.get("nitros"),
            "nitro_rank": nitro.get("rank"),
            "nitro_last": nitro.get("lastNitro"),
        })
        rows.append(s)

    # Pretty print
    print(f"\n=== DEXTools HOT PAIRS + NITRO — chain={chain} ===")
    for i, r in enumerate(rows, 1):
        print(
            f"{i:02d}. {r['base']}/{r['quote']}  "
            f"pair={r['pair']}  dex={r['dex']}  liq=${r['liquidity_usd']}  "
            f"vol24h=${r['volume24h_usd']}  tx24={r['txns24h']}  "
            f"nitros={r.get('nitros')}  rank={r.get('nitro_rank')}"
        )

if __name__ == "__main__":
    # Example: python dextools_hotpairs_and_nitro.py
    main(chain=os.getenv("CHAIN", "solana"), limit=int(os.getenv("LIMIT", "30")))
