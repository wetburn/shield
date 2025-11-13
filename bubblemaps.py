import os
import requests

BM_BASE = "https://api.bubblemaps.io"
API_KEY = os.getenv("BUBBLEMAPS_API_KEY", "")

def get_map_clusters(chain: str, token_address: str) -> dict:
    headers = {"X-ApiKey": API_KEY}
    params = {
        "use_magic_nodes": "true",
        "return_nodes": "false",
        "return_relationships": "false",
        "return_clusters": "true",
        "return_decentralization_score": "true",
    }
    try:
        r = requests.get(
            f"{BM_BASE}/maps/{chain}/{token_address}",
            headers=headers, params=params, timeout=30
        )
        if r.status_code in (400, 404):
            return {"clusters": []}
        r.raise_for_status()
        return r.json()
    except requests.RequestException:
        return {"clusters": []}

def get_top_cluster(data: dict) -> dict | None:
    clusters = data.get("clusters") or []
    if not clusters:
        return None
    return sorted(clusters, key=lambda c: c.get("share", 0) or 0, reverse=True)[0]

def summarize_bundles(data: dict, min_cluster_size: int = 2) -> dict:
    """
    Suma TODOS los clusters bundleados (holder_count >= min_cluster_size).
    Devuelve:
      {
        "total_share": float,              # 0..1
        "clusters_count": int,
        "holders_flat": [pubkey,...],     # únicos
        "holders_count": int
      }
    """
    clusters = data.get("clusters") or []
    total_share = 0.0
    holders_flat = []
    clusters_count = 0

    for c in clusters:
        hcount = int(c.get("holder_count") or 0)
        if hcount >= min_cluster_size:
            clusters_count += 1
            share = float(c.get("share") or 0.0)
            total_share += share
            # añadir holders si vienen
            hs = c.get("holders") or []
            if isinstance(hs, list):
                holders_flat.extend(hs)

    # únicos y en el mismo orden aproximado
    seen = set()
    uniq = []
    for h in holders_flat:
        if h not in seen:
            uniq.append(h)
            seen.add(h)

    return {
        "total_share": total_share,
        "clusters_count": clusters_count,
        "holders_flat": uniq,
        "holders_count": len(uniq),
    }
