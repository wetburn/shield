import os
import requests
import html
import time
import re
from urllib.parse import quote_plus

# =========================
# Helpers de entorno
# =========================

def _get_tg_env():
    return os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")

def _x_api_enabled() -> bool:
    need = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
    missing = [k for k in need if not os.getenv(k)]
    if missing:
        print("X disabled: faltan", ",".join(missing))
        return False
    try:
        import requests_oauthlib  # noqa
    except Exception:
        print("X disabled: falta requests-oauthlib")
        return False
    if os.getenv("X_TWEET","false").lower() != "true":
        print("X disabled: X_TWEET != true")
        return False
    return True


# =========================
# Telegram
# =========================

def _tg_send(text_html: str) -> bool:
    TG_TOKEN, TG_CHAT = _get_tg_env()
    if not TG_TOKEN or not TG_CHAT:
        print("TG: faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID")
        return False

    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    data = {"chat_id": TG_CHAT, "text": text_html, "parse_mode": "HTML", "disable_web_page_preview": False}

    for attempt in (1, 2):
        try:
            resp = requests.post(url, data=data, timeout=20)
            if resp.status_code == 200:
                print("TG resp:", resp.status_code)
                return True
            if resp.status_code == 429 and attempt == 1:
                try:
                    wait = int(resp.json().get("parameters", {}).get("retry_after", 1))
                except Exception:
                    wait = 1
                print(f"TG 429: retry_after={wait}s"); time.sleep(wait); continue
            print("TG resp non-200:", resp.status_code, resp.text[:200])
            return False
        except Exception as e:
            print("TG error:", repr(e))
            return False


# =========================
# Twitter/X
# =========================

def _x_oauth_session():
    if not _x_api_enabled():
        return None
    try:
        from requests_oauthlib import OAuth1Session
        return OAuth1Session(
            os.getenv("X_API_KEY"),
            client_secret=os.getenv("X_API_SECRET"),
            resource_owner_key=os.getenv("X_ACCESS_TOKEN"),
            resource_owner_secret=os.getenv("X_ACCESS_SECRET"),
        )
    except Exception as e:
        print("X oauth error:", repr(e))
        return None

def _x_tweet(text: str) -> bool:
    sess = _x_oauth_session()
    if not sess:
        print("[X] tweet skip: oauth session not ready")
        return False
    try:
        r = sess.post("https://api.twitter.com/1.1/statuses/update.json",
                      data={"status": text}, timeout=20)
        print("X resp:", r.status_code, r.text[:200])
        return r.status_code == 200
    except Exception as e:
        print("X error:", repr(e))
        return False

def _x_intent_url(text: str) -> str:
    t = text.strip()
    if len(t) > 270: t = t[:267] + "…"
    return f"https://twitter.com/intent/tweet?text={quote_plus(t)}"


# =========================
# Formato de $ticker
# =========================

def _fmt_ticker(symbol: str) -> str:
    s = (symbol or "").strip()
    s = re.sub(r"\s+", "", s)
    if not s: return ""
    return s if s.startswith("$") else f"${s}"


# =========================
# 100 mensajes únicos por % bundle (0..100)
# =========================

_MSG_PREFIX = ["🟢","🟡","🟠","🔴","💀","⚡","🚧","🚩","👀","🐳","🛡️","🧠","🔥","🧨","💎","🌱","🏴‍☠️","🎯","🧵","🪫"]
_MSG_TONE = [
    "Decentralized vibes","Light insider clustering","Medium risk",
    "High risk","Extreme risk","Insider activity spotted",
    "Owner control suspected","Bundle detected","Distribution looks fair",
    "Potential exit-liquidity scenario"
]
_MSG_ENDING = [
    "trade carefully.","watch closely.","DYOR.","manage risk.",
    "not financial advice.","stay safe.","volatility ahead.",
    "liquidity can move fast.","avoid becoming exit liquidity.","keep alerts on."
]

def _story_for_percent(percent: int, clusters: int, wallets: int, risk_label: str) -> str:
    p = max(0, min(100, int(round(percent))))
    pr = _MSG_PREFIX[p % len(_MSG_PREFIX)]
    tn = _MSG_TONE[(p * 3 + clusters) % len(_MSG_TONE)]
    ed = _MSG_ENDING[(p * 7 + wallets) % len(_MSG_ENDING)]
    rl_map = {"NONE":"No bundle risk","LOW":"Low bundle risk","MED":"Medium bundle risk","HIGH":"High bundle risk","SCAM":"Extreme bundle risk"}
    human = rl_map.get(risk_label, "Bundle status")
    return f"{pr} {human} — total bundled ~{p}% (clusters: {clusters}, wallets: {wallets}); {tn}, {ed}"


# =========================
# Publicación NUEVO TOKEN (X MED/HIGH/SCAM)
# =========================

def post_new_token(pair: dict, symbol: str, name: str, token_address: str,
                   bundle: dict | None, risk: tuple[str, str] = ("NONE", "🟢")) -> bool:
    risk_label, risk_emoji = risk
    total_share = float((bundle or {}).get("total_share", 0.0))
    clusters_count = int((bundle or {}).get("clusters_count", 0))
    holders_count = int((bundle or {}).get("holders_count", 0))

    pct_int = int(round(total_share * 100))
    story = _story_for_percent(pct_int, clusters_count, holders_count, risk_label)

    ca = html.escape(token_address)
    pair_addr = html.escape(str(pair.get("pairAddress", "")))
    dex = html.escape(str(pair.get("dexId", "")))
    url = html.escape(str(pair.get("url", "")))
    # fallback: si name viene vacío, usamos el símbolo
    sym = _fmt_ticker(symbol)
    nm = html.escape(name if (name and name.strip()) else symbol)
    sym_html = html.escape(sym) if sym else ""

    bundled_txt = f"{total_share*100:.1f}% across {clusters_count} clusters / {holders_count} wallets"

    # ----- Twitter/X (MED/HIGH/SCAM) -----
    tweeted = False
    intent_line = ""
    print(f"[X] risk_label={risk_label} total_share={total_share:.4f} clusters={clusters_count} holders={holders_count}")
    if risk_label in ("MED", "HIGH", "SCAM"):
        tweet_text = (
            f"{risk_emoji} {risk_label} | {sym} — {name if name else symbol} (Sol)\n"
            f"{story}\n"
            f"CA: {token_address}\n"
            f"{pair.get('url')}"
        )
        tweeted = _x_tweet(tweet_text)
        print(f"[X] attempted tweet MED/HIGH/SCAM -> {'OK' if tweeted else 'NO_API_OR_FAIL'}")
        if not tweeted and not _x_api_enabled():
            intent_line = f"\n\n<a href=\"{html.escape(_x_intent_url(tweet_text))}\">Tweet this ↗️</a>"
    else:
        print(f"[X] skip tweet (risk={risk_label}; only MED/HIGH/SCAM)")

    text = (
        f"{story}\n\n"
        f"<b>{sym_html}</b> — {nm}\n"
        f"Token (mint): <code>{ca}</code>\n"
        f"Pair: <code>{pair_addr}</code>\n"
        f"DEX: {dex}\n"
        f"Bundled (total): {html.escape(bundled_txt)}\n"
        f"{url}"
        f"{intent_line}"
    )
    return _tg_send(text)


# =========================
# Utilidades formato cantidades
# =========================

def _fmt_amount(amount_int: int, decimals: int) -> str:
    if decimals <= 0:
        return str(amount_int)
    s = amount_int / (10 ** decimals)
    if s >= 1:
        return f"{s:,.4f}".rstrip('0').rstrip('.')
    return f"{s:.8f}".rstrip('0').rstrip('.')


# =========================
# Publicación ALERTA DE VENTA (X SIEMPRE)
# =========================

def post_sell_alert(token_mint: str, holder: str, drop_pct: float, symbol: str = "",
                    name: str = "", sold_int: int | None = None,
                    supply_int: int | None = None, decimals: int = 0,
                    bundle_total_share: float | None = None):
    # fallbacks robustos
    sym = _fmt_ticker(symbol) if symbol else ""
    name_s = name if (name and name.strip()) else (symbol if symbol else "Unknown")

    # % supply y cantidad vendida
    pct_supply_txt = ""
    sold_txt = ""
    if sold_int is not None and supply_int and supply_int > 0:
        pct_supply = sold_int / supply_int
        pct_supply_txt = f" (~{pct_supply*100:.6f}% of supply)"
        sold_txt = _fmt_amount(sold_int, decimals)

    # contexto de bundle total
    context = ""
    if bundle_total_share is not None:
        context = f"\nContext: insider clusters control ~{bundle_total_share*100:.1f}% of supply."

    # link de Dexscreener por mint (búsqueda universal)
    dxs_link = f"https://dexscreener.com/?q={quote_plus(token_mint)}"

    # Telegram
    header = f"⚠️ <b>Sell detected (developer/insider cluster)</b>\nThis is NOT retail — a bundled wallet moved tokens."
    body = (
        f"\n<b>{html.escape(sym)} — {html.escape(name_s)}</b>\n"
        f"Token (mint): <code>{html.escape(token_mint)}</code>\n"
        f"Wallet: <code>{html.escape(holder)}</code>\n"
        f"Balance drop (wallet): {drop_pct*100:.2f}%\n"
        + (f"Sold: {sold_txt}{pct_supply_txt}\n" if sold_txt else "")
        + f"DEX Screener: {html.escape(dxs_link)}"
        + context
    )
    _tg_send(header + body)

    # Twitter/X
    tweet = (
        f"⚠️ Dev/insider sell {sym} {name_s}\n"
        f"Drop {drop_pct*100:.2f}%"
        + (f" | Sold ~{sold_txt}{pct_supply_txt}" if sold_txt else "")
        + f"\n{dxs_link}"
    )
    tweeted = _x_tweet(tweet)
    if not tweeted and not _x_api_enabled():
        print("X intent:", _x_intent_url(tweet))
