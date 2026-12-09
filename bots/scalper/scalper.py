#!/usr/bin/env python3
"""[GitHub Actions 5-minute-pass version, see README] Bot 2: PAPER-ONLY aggressive scalper for Lizzy. Pure Python, no LLM, no keys, no orders (public market data only).

STRATEGY (1m breakout momentum scalp):
  ENTRY  last closed 1m candle closes above the highest high of the previous 20 closed 1m candles, on >=2x average volume,
         above its 1m EMA30, with ATR(14)% >= 0.12% (so a 0.8% move is plausible) and live spread <= 0.15%.
  EXIT   take-profit +0.8% | stop -0.5% | lock: once +0.5% reached, stop moves to +0.15% | time stop 20 min.
REALISM  buys walk the real ask book, sells walk the real bid book (spread + depth count); fee 0.098% per side
         (XRPUSDT 0.196%) from Bitrue FAQ 'Trading Fees on Bitrue'. No assumed slippage beyond the book walk.
LIMITS   $2/trade, 5 positions, halt for the day at -$3 equity vs start-of-day (flatten + no entries), KILL file blocks entries.
Usage: python3 scalper.py [--reset-halt] [--refresh-universe]"""
import csv, json, math, os, re, sys, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import bitrue_client as b

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
STATE, TRADES, EQUITY, UNIV, KILL, BACKOFF = P("state.json"), P("trades.csv"), P("equity.csv"), P("universe.json"), P("KILL"), P("backoff_until")
TZ = dt.timezone(dt.timedelta(hours=2))
CFG = dict(
    start_usd=39.52, trade_usd=2.0, max_positions=5, daily_loss_limit=3.0,
    fee=0.00098, fee_override={"XRPUSDT": 0.00196},
    universe_size=25, min_quote_vol=1_000_000, max_universe_spread=0.0025, universe_ttl=3600,
    lookback=20, vol_mult=2.0, atr_min=0.0012, ema_n=30, max_entry_spread=0.002, max_chase=0.003,
    scan_candles=5, replay_slip=0.0005,
    tp=0.008, sl=0.005, lock_trigger=0.005, lock_stop=0.0015, max_hold_s=1200, cooldown_s=600,
)
STABLES = {"USDC", "USD1", "USDE", "RLUSD", "FDUSD", "TUSD", "DAI", "USDP", "PYUSD", "USDD", "USDT", "BUSD", "EURI", "XUSD", "USDS", "USDG"}
COMMODITY_PEGGED = {"PAXG", "XAUT"}
MEMES = {"DOGE", "SHIB", "PEPE", "BONK", "FLOKI", "WIF", "TRUMP", "MEME", "BOME", "TURBO", "MOG", "POPCAT", "BRETT", "NEIRO", "PNUT", "GOAT", "FARTCOIN", "SPX", "MEW", "DOGS", "HMSTR", "CATI", "PENGU", "BABYDOGE", "ELON", "SATS", "1000SATS", "MOODENG", "ACT", "AI16Z", "WEN", "MYRO", "LADYS", "BONE", "CAT", "PUMP"}
def fee_rate(sym): return CFG["fee_override"].get(sym, CFG["fee"])
def now(): return dt.datetime.now(TZ)
def iso(): return now().isoformat(timespec="seconds")
def ema(vals, n):
    k = 2 / (n + 1); e = vals[0]
    for v in vals[1:]: e = v * k + e * (1 - k)
    return e

class Weight:  # counts request weight used this run (documented limit: 1200/min per exchangeInfo docs; live exchangeInfo says 30000/min)
    used = 0
def get(path, params=None, w=1):
    Weight.used += w
    return b._get(path, params)

def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    eq = CFG["start_usd"]
    return dict(cash=eq, positions={}, day=str(now().date()), day_start_equity=eq, day_pnl=0.0, consec_losses=0,
                halted=False, halt_reason="", realized_total=0.0, start_equity=eq, cooldowns={})
def save_state(s):
    json.dump(s, open(STATE + ".tmp", "w"), indent=1); os.replace(STATE + ".tmp", STATE)
def csv_append(path, header, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(header)
        w.writerow(row)
def trade_log(*row):
    # idempotent: never write the same trade twice, even if two passes ever overlapped
    if os.path.exists(TRADES) and any(r[1:8] == [str(x) for x in row[1:8]] for r in csv.reader(open(TRADES))): return
    csv_append(TRADES, ["time_sast", "action", "symbol", "qty", "price", "fee_usd", "pnl_usd", "cash_after", "reason"], row)

# ---------- universe ----------
def build_universe():
    info = get("/api/v1/exchangeInfo")
    rules = {}
    for s in info["symbols"]:
        sym = s["symbol"].upper()
        if not sym.endswith("USDT") or s["status"] != "TRADING": continue
        lot = [f for f in s["filters"] if f["filterType"] == "LOT_SIZE"]
        if not lot: continue
        rules[sym] = dict(min_qty=float(lot[0]["minQty"]), min_val=float(lot[0]["minVal"]), step=float(lot[0]["stepSize"]))
    tick = get("/api/v1/ticker/24hr", w=40)
    cands = []
    for t in tick:
        sym = t["symbol"].upper()
        if sym not in rules: continue
        base = sym[:-4]
        if base in STABLES or base in COMMODITY_PEGGED or base in MEMES: continue
        if re.search(r"\d+[LS]$", base) or re.search(r"(UP|DOWN|BULL|BEAR)$", base): continue   # leveraged tokens
        if re.search(r"ON$", base) and len(base) > 5: continue                                  # Ondo tokenized stocks e.g. NVDAON
        try: qv, bid, ask = float(t["quoteVolume"] or 0), float(t["bidPrice"]), float(t["askPrice"])
        except Exception: continue
        if qv < CFG["min_quote_vol"] or bid <= 0 or ask <= 0: continue
        spread = (ask - bid) / ((ask + bid) / 2)
        if spread > CFG["max_universe_spread"]: continue
        r = rules[sym]
        if r["min_val"] > CFG["trade_usd"]: continue
        if r["min_qty"] * ask > CFG["trade_usd"]: continue
        cands.append((qv, sym, spread))
    cands.sort(reverse=True)
    pairs = [dict(symbol=s, quote_vol=q, spread=round(sp, 5), **rules[s]) for q, s, sp in cands[:CFG["universe_size"]]]
    u = dict(built=time.time(), built_sast=iso(), pairs=pairs)
    json.dump(u, open(UNIV, "w"), indent=1)
    return u
def get_universe(force=False):
    if not force and os.path.exists(UNIV):
        u = json.load(open(UNIV))
        if time.time() - u["built"] < CFG["universe_ttl"]: return u
    return build_universe()

# ---------- market ----------
def book(sym):
    d = get("/api/v1/depth", {"symbol": sym, "limit": 5})
    return [(float(p), float(q)) for p, q, *_ in d["bids"]], [(float(p), float(q)) for p, q, *_ in d["asks"]]
def walk(levels, qty):
    """VWAP to fill qty through levels; None if book (top 5) too thin."""
    need, cost = qty, 0.0
    for p, q in levels:
        t = min(need, q); cost += t * p; need -= t
        if need <= 1e-12: return cost / qty
    return None
def klines(sym):
    d = get("/api/v1/market/kline", {"symbol": sym, "scale": "1m", "limit": 45})["data"]
    return [dict(t=int(k["i"]), o=float(k["o"]), h=float(k["h"]), l=float(k["l"]), c=float(k["c"]), v=float(k["v"])) for k in d][:-1]  # drop in-progress candle
def signal(k, age=0):
    L = CFG["lookback"]
    if len(k) < L + 2: return None
    last, prior = k[-1], k[-1 - L:-1]
    hh = max(x["h"] for x in prior); avgv = sum(x["v"] for x in prior) / L
    atr = sum((x["h"] - x["l"]) / x["c"] for x in k[-14:]) / 14
    e = ema([x["c"] for x in k], CFG["ema_n"])
    ok = last["c"] > hh and avgv > 0 and last["v"] >= CFG["vol_mult"] * avgv and last["c"] > e and atr >= CFG["atr_min"]
    return dict(ok=ok, close=last["c"], hh=hh, vol_ratio=last["v"] / avgv if avgv else 0, atr=atr, age=age)

# ---------- trading ----------
def close_pos(s, sym, bids, reason, px=None):
    if sym not in s["positions"]: return 0.0   # already closed: never close (or log) twice
    p = s["positions"][sym]
    if px is None: px = walk(bids, p["qty"]) or bids[0][0]          # thin book: fall back to best bid
    fee = p["qty"] * px * fee_rate(sym)
    pnl = p["qty"] * (px - p["entry"]) - fee - p["entry_fee"]
    s["cash"] += p["qty"] * px - fee; del s["positions"][sym]
    s["day_pnl"] += pnl; s["realized_total"] += pnl
    s["consec_losses"] = s["consec_losses"] + 1 if pnl < 0 else 0
    s["cooldowns"][sym] = time.time() + CFG["cooldown_s"]
    trade_log(iso(), "SELL", sym, p["qty"], round(px, 8), round(fee, 6), round(pnl, 6), round(s["cash"], 4), reason)
    return pnl

def main():
    args = sys.argv[1:]
    s = load_state()
    if "--reset-halt" in args: s.update(halted=False, halt_reason=""); save_state(s); print("halt cleared"); return
    if os.path.exists(BACKOFF) and time.time() < float(open(BACKOFF).read() or 0):
        print(f"{iso()} backoff active, skipping"); return
    u = get_universe(force="--refresh-universe" in args)
    pairs = {p["symbol"]: p for p in u["pairs"]}
    today = str(now().date())
    marks = {}  # sym -> best bid, for equity
    def equity(): return s["cash"] + sum(p["qty"] * marks.get(k, p["entry"]) for k, p in s["positions"].items())
    # 1. manage open positions
    exits = []
    # 1a. 5-minute pass: replay the closed 1m candles since entry so a TP/SL touched between passes is not missed.
    #     Pessimistic order inside a candle: stop first, then lock-stop, then take-profit. Fills at the level (stops with extra slippage).
    for sym, p in list(s["positions"].items()):
        try: ks = klines(sym)
        except b.BitrueError: continue
        for k in ks:
            if k["t"] <= p["t0"]: continue          # only candles that opened after entry
            pk = p.get("peak", 0.0); e = p["entry"]; rpx = rr = None
            if k["l"] <= e * (1 - CFG["sl"]):
                rpx, rr = min(e * (1 - CFG["sl"]), k["o"]) * (1 - CFG["replay_slip"]), f"stop {-CFG['sl']*100:+.2f}% (candle replay)"
            elif pk >= CFG["lock_trigger"] and k["l"] <= e * (1 + CFG["lock_stop"]):
                rpx, rr = min(e * (1 + CFG["lock_stop"]), k["o"]) * (1 - CFG["replay_slip"]), f"lock-stop {CFG['lock_stop']*100:+.2f}% (peak {pk*100:.2f}%, candle replay)"
            elif k["h"] >= e * (1 + CFG["tp"]):
                rpx, rr = e * (1 + CFG["tp"]), f"take-profit {CFG['tp']*100:+.2f}% (candle replay)"
            if rr:
                close_pos(s, sym, None, rr, px=rpx); break
            p["peak"] = max(pk, k["h"] / e - 1)
    for sym, p in list(s["positions"].items()):
        bids, asks = book(sym); marks[sym] = bids[0][0]
        bid = bids[0][0]; g = bid / p["entry"] - 1
        p["peak"] = max(p.get("peak", g), g)
        age = time.time() - p["t0"]; reason = None
        if g >= CFG["tp"]: reason = f"take-profit {g*100:+.2f}%"
        elif g <= -CFG["sl"]: reason = f"stop {g*100:+.2f}%"
        elif p["peak"] >= CFG["lock_trigger"] and g <= CFG["lock_stop"]: reason = f"lock-stop {g*100:+.2f}% (peak {p['peak']*100:.2f}%)"
        elif age >= CFG["max_hold_s"]: reason = f"time-stop {age/60:.0f}m {g*100:+.2f}%"
        if reason: exits.append((sym, bids, reason))
    for sym, bids, reason in exits: close_pos(s, sym, bids, reason); marks.pop(sym, None)
    # 2. day roll / halt
    if s["day"] != today:
        s.update(day=today, day_pnl=0.0, day_start_equity=equity(), halted=False, halt_reason="")
    day_loss = equity() - s["day_start_equity"]
    if day_loss <= -CFG["daily_loss_limit"] and not s["halted"]:
        s["halted"], s["halt_reason"] = True, f"daily loss {day_loss:.2f} <= -{CFG['daily_loss_limit']}"
        for sym in list(s["positions"]):
            bids, _ = book(sym); close_pos(s, sym, bids, "HALT flatten: " + s["halt_reason"]); marks.pop(sym, None)
    blocked = "KILL file" if os.path.exists(KILL) else ("halted: " + s["halt_reason"] if s["halted"] else None)
    # 3. scan
    sigs, scanned = [], 0
    def scan(sym):
        try:
            ks = klines(sym)
            for j in range(CFG["scan_candles"]):          # most recent breakout among the last 5 closed 1m candles
                sg = signal(ks[:len(ks) - j] if j else ks, j)
                if sg and sg["ok"]: return sym, sg
            return sym, signal(ks)
        except b.BitrueError as e: return sym, str(e)
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(scan, list(pairs)))
    errs = [r for r in results if isinstance(r[1], str)]
    for sym, sg in results:
        if isinstance(sg, str):
            if "429" in sg or "418" in sg:
                open(BACKOFF, "w").write(str(time.time() + 600)); print(f"{iso()} RATE LIMIT hit -> backing off 10 min"); save_state(s); return
            continue
        scanned += 1
        if sg and sg["ok"]: sigs.append((sg["vol_ratio"], sym, sg))
    sigs.sort(reverse=True); opened = []
    if not blocked:
        for _, sym, sg in sigs:
            if len(s["positions"]) >= CFG["max_positions"]: break
            if sym in s["positions"] or s["cooldowns"].get(sym, 0) > time.time(): continue
            r = pairs[sym]
            bids, asks = book(sym)
            bid, ask = bids[0][0], asks[0][0]
            if (ask - bid) / ((ask + bid) / 2) > CFG["max_entry_spread"] or ask > sg["close"] * (1 + CFG["max_chase"]): continue
            qty = math.floor(CFG["trade_usd"] / ask / r["step"] + 1e-9) * r["step"]; qty = round(qty, 8)
            if qty < r["min_qty"] or qty * ask < r["min_val"]: continue
            px = walk(asks, qty)
            if px is None: continue
            fee = qty * px * fee_rate(sym)
            if qty * px + fee > s["cash"]: continue
            s["cash"] -= qty * px + fee
            s["positions"][sym] = dict(qty=qty, entry=px, entry_fee=fee, time=iso(), t0=time.time(), peak=0.0)
            marks[sym] = bid; opened.append(sym)
            trade_log(iso(), "BUY", sym, qty, round(px, 8), round(fee, 6), 0, round(s["cash"], 4),
                      f"breakout >{sg['hh']:.8g} vol x{sg['vol_ratio']:.1f} atr {sg['atr']*100:.2f}% cost ${qty*px:.3f}")
    eq = equity()
    csv_append(EQUITY, ["time_sast", "equity", "cash", "open"], [iso(), round(eq, 5), round(s["cash"], 4), len(s["positions"])])
    save_state(s)
    print(f"{iso()} equity ${eq:.4f} cash ${s['cash']:.2f} open {len(s['positions'])} scanned {scanned}/{len(pairs)} (errs {len(errs)}) "
          f"signals {len(sigs)} opened {opened} closed {[e[0] for e in exits]} day_pnl ${s['realized_total']:+.4f} weight {Weight.used} blocked={blocked}")

if __name__ == "__main__":
    try: main()
    except b.BitrueError as e:
        if "429" in str(e) or "418" in str(e): open(BACKOFF, "w").write(str(time.time() + 600))
        sys.exit(f"{iso()} data error (no action taken): {e}")
