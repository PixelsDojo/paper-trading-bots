"""Minimal Bitrue spot client, PUBLIC market data only. No API keys, no signed calls, no orders."""
import json, urllib.parse, urllib.request, urllib.error

BASE = "https://openapi.bitrue.com"

class BitrueError(Exception):
    pass

def _get(path, params=None, timeout=15):
    params = dict(params or {})
    headers = {"User-Agent": "paper-trading-bots/1.0"}
    qs = urllib.parse.urlencode(params)
    url = BASE + path + ("?" + qs if qs else "")
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:300]
        raise BitrueError(f"HTTP {e.code} on {path}: {body}")
    except Exception as e:
        raise BitrueError(f"{type(e).__name__} on {path}")

# ---- public ----
def exchange_info():            return _get("/api/v1/exchangeInfo")
def ticker_price(symbol):       return float(_get("/api/v1/ticker/price", {"symbol": symbol})["price"])
def klines(symbol, scale="15m", limit=100):
    return _get("/api/v1/market/kline", {"symbol": symbol, "scale": scale, "limit": limit})
