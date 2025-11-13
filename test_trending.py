import requests

BASE = "https://api.dexscreener.com"
HEADERS = {
    "User-Agent": "rugdefender/1.0 (+https://example.com)",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "close",
}

routes = [
    (f"{BASE}/latest/dex/tokens/trending", {"chain":"solana","limit":"30"}),
    (f"{BASE}/dex/tokens/trending", {"chain":"solana","limit":"30"}),
    (f"{BASE}/latest/dex/trending", {"chain":"solana","limit":"30"}),
    (f"{BASE}/dex/trending", {"chain":"solana","limit":"30"}),
    (f"{BASE}/latest/dex/search", {"q":"chain:solana","sort":"trending","order":"desc","limit":"30"}),
    (f"{BASE}/dex/search", {"q":"chain:solana","sort":"trending","order":"desc","limit":"30"}),
]

for url, params in routes:
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=20)
        print("\nURL:", r.url)
        print("Status:", r.status_code)
        txt = r.text
        print("Body head:", txt[:300].replace("\n"," ") if txt else "")
        try:
            js = r.json()
        except Exception:
            js = None
        if isinstance(js, dict) and "pairs" in js:
            pairs = js.get("pairs") or []
            print("pairs:", len(pairs))
            if pairs:
                p0 = pairs[0]
                print("sample keys:", list(p0.keys())[:10])
        elif isinstance(js, list):
            print("list items:", len(js))
            if js:
                print("sample keys:", list(js[0].keys())[:10])
        else:
            print("json type:", type(js).__name__)
    except Exception as e:
        print("ERROR:", repr(e))
