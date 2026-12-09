#!/usr/bin/env python3
"""[GitHub Actions 15-minute-pass version] Bot 3: "Phantom (bot 3 solana)" PAPER-ONLY SOL/USDC trend bot for Lizzy.
No keys, no wallet, no transactions. Public data only (Jupiter lite quote API, Coinbase/Kraken public candles).

STRATEGY (15m trend-breakout, long-only spot SOL/USDC; hold USDC when flat):
  ENTRY  last CLOSED 15m candle: EMA9 > EMA21 (uptrend), close > EMA9, close > highest high of the previous 12 closed candles (3h breakout),
         ATR(14)% big enough that the take-profit distance is >= 3x the round-trip cost measured from LIVE Jupiter quotes
         (buy quote and sell quote of the same size vs the feed mid price) and the round-trip cost is <= 1.0%.
  EXIT   take-profit = clamp(2.5 x ATR%, 0.8%, 3%) | stop = clamp(1.25 x ATR%, 0.5%, 1.5%) | once +1 x ATR% is reached the stop moves to breakeven+costs
         | trend break (close < EMA21) | time stop 8h. Exits triggered inside a candle are replayed from the 15m high/low since entry.
REALISM  fills use the real Jupiter swap quote outAmount (includes price impact, route fees, LP spread) for $1 buys and the matching sell;
         plus network cost per swap = 0.000005 SOL base + 0.00002 SOL priority fee, paid in SOL at the current price.
         If Jupiter is unreachable the bot uses the feed mid price with an assumed 0.40% per-side cost and tags the trade "fallback".
LIMITS   SOL/USDC only, $1 max per trade, 1 position, halt for the day at -$1.50 equity vs start-of-day (flatten + no entries until next day),
         KILL file in this folder blocks entries (and exits stay allowed).
LIVE     LIVE=false by default. Real swap code is a disabled stub (live_swap) that raises. See bots/phantom/README.md.
Usage: python3 phantom_bot.py [--reset-halt]"""
import csv, json, os, sys, time, urllib.parse, urllib.request, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
STATE, TRADES, EQUITY, KILL = P("state.json"), P("trades.csv"), P("equity.csv"), P("KILL")
TZ = dt.timezone(dt.timedelta(hours=2))
SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SYM = "SOLUSDC"
LIVE = os.environ.get("LIVE", "false").strip().lower() == "true"
JUP = "https://lite-api.jup.ag/swap/v1/quote"
CFG = dict(
    start_usd=11.0, trade_usd=1.0, daily_loss_limit=1.5, slippage_bps=50,
    base_fee_sol=0.000005, prio_fee_sol=0.00002, fallback_side_cost=0.004,
    ema_fast=9, ema_slow=21, breakout=12, atr_n=14, max_cost=0.01, cost_mult=3.0,
    tp_atr=2.5, tp_min=0.008, tp_max=0.03, sl_atr=1.25, sl_min=0.005, sl_max=0.015, be_atr=1.0,
    max_hold_s=8 * 3600, cooldown_s=3600, replay_slip=0.001,
)
def now(): return dt.datetime.now(TZ)
def iso(): return now().isoformat(timespec="seconds")
def http(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "paper-trading-bots/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode())
def ema(vals, n):
    k = 2 / (n + 1); e = vals[0]
    for v in vals[1:]: e = v * k + e * (1 - k)
    return e
def atr_pct(c, n):  # c = [(t,o,h,l,close)...] oldest->newest, closed candles
    trs = [max(c[i][2] - c[i][3], abs(c[i][2] - c[i - 1][4]), abs(c[i][3] - c[i - 1][4])) for i in range(1, len(c))]
    return sum(trs[-n:]) / n / c[-1][4]

# ---------- public data ----------
def candles():
    """15m candles oldest->newest incl. the still-forming one last. Coinbase -> Kraken -> Bitrue fallbacks."""
    errs = []
    try:
        d = http("https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=900")
        c = sorted([(int(x[0]), float(x[3]), float(x[2]), float(x[1]), float(x[4])) for x in d]); return c, "coinbase"
    except Exception as e: errs.append(f"coinbase {type(e).__name__}")
    try:
        d = http("https://api.kraken.com/0/public/OHLC?pair=SOLUSD&interval=15")["result"]["SOLUSD"]
        c = [(int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4])) for x in d]; return c, "kraken"
    except Exception as e: errs.append(f"kraken {type(e).__name__}")
    try:
        sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
        import bitrue_client as b
        d = b.klines("SOLUSDT", "15m", 100)
        c = sorted([(int(x["idx"]) // 1000, float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])) for x in d]); return c, "bitrue"
    except Exception as e: errs.append(f"bitrue {type(e).__name__}")
    raise RuntimeError("no candle source: " + "; ".join(errs))

def jup_quote(inp, out, amount):
    q = urllib.parse.urlencode(dict(inputMint=inp, outputMint=out, amount=amount, slippageBps=CFG["slippage_bps"]))
    d = http(f"{JUP}?{q}")
    return int(d["outAmount"]), float(d.get("priceImpactPct") or 0)

def net_fee_usd(price): return (CFG["base_fee_sol"] + CFG["prio_fee_sol"]) * price

def buy_fill(usd, mid):
    """-> (sol_qty, exec_price, fee_usd, src). Real Jupiter quote; fallback = mid + assumed cost."""
    try:
        out, _ = jup_quote(USDC, SOL, int(round(usd * 1e6)))
        qty = out / 1e9; px = usd / qty; src = "jupiter"
    except Exception:
        px = mid * (1 + CFG["fallback_side_cost"]); qty = usd / px; src = "fallback"
    fee = net_fee_usd(mid); qty -= fee / mid  # network cost paid in SOL
    return qty, px, fee, src
def sell_fill(qty, mid):
    """-> (usd_proceeds_after_fee, exec_price, fee_usd, src)"""
    try:
        out, _ = jup_quote(SOL, USDC, int(qty * 1e9)); usd = out / 1e6; px = usd / qty; src = "jupiter"
    except Exception:
        px = mid * (1 - CFG["fallback_side_cost"]); usd = qty * px; src = "fallback"
    fee = net_fee_usd(mid)
    return usd - fee, px, fee, src

def live_swap(*_a, **_k):
    """DISABLED STUB. Real signing is intentionally NOT implemented. To go live later (only with Lizzy's okay): fund the wallet with SOL,
    add repo secret SOLANA_PRIVATE_KEY, set LIVE=true in the workflow, and implement Jupiter /swap + sign here. Reads the key only when LIVE=true."""
    if not LIVE: raise RuntimeError("live_swap called while LIVE=false")
    if not os.environ.get("SOLANA_PRIVATE_KEY"): raise RuntimeError("LIVE=true but SOLANA_PRIVATE_KEY secret missing")
    raise NotImplementedError("live signing not implemented yet (stub)")

# ---------- state ----------
def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    eq = CFG["start_usd"]
    return dict(cash=eq, positions={}, day=str(now().date()), day_start_equity=eq, day_pnl=0.0, halted=False, halt_reason="",
                realized_total=0.0, start_equity=eq, equity=eq, cooldown_until=0, last_pass_ts=0, mode="paper")
def save_state(s):
    json.dump(s, open(STATE + ".tmp", "w"), indent=1); os.replace(STATE + ".tmp", STATE)
def csv_append(path, header, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(header)
        w.writerow(row)
def trade_log(*row):
    if os.path.exists(TRADES) and any(r[1:8] == [str(x) for x in row[1:8]] for r in csv.reader(open(TRADES))): return
    csv_append(TRADES, ["time_sast", "action", "symbol", "qty", "price", "fee_usd", "pnl_usd", "cash_after", "reason"], row)

def main():
    if LIVE:
        print("LIVE=true requested, but live trading is a disabled stub. Refusing to run."); live_swap(); return 1
    s = load_state()
    if "--reset-halt" in sys.argv: s["halted"] = False; s["halt_reason"] = ""
    c, src = candles()
    closed = c[:-1] if time.time() < c[-1][0] + 900 else c   # drop forming candle
    cl = [x[4] for x in closed]
    mid = c[-1][4]
    pos = s["positions"].get(SYM)
    # day roll
    today = str(now().date())
    mark = (pos["qty"] * mid if pos else 0.0)
    equity0 = s["cash"] + mark
    if s["day"] != today:
        s.update(day=today, day_start_equity=equity0, day_pnl=0.0, halted=False, halt_reason="")
    notes = []
    ema_f, ema_s = ema(cl[-60:], CFG["ema_fast"]), ema(cl[-60:], CFG["ema_slow"])
    a = atr_pct(closed[-(CFG["atr_n"] + 1):], CFG["atr_n"])
    tp_pct = min(max(CFG["tp_atr"] * a, CFG["tp_min"]), CFG["tp_max"])
    sl_pct = min(max(CFG["sl_atr"] * a, CFG["sl_min"]), CFG["sl_max"])

    def close_pos(reason, level=None):
        nonlocal pos
        usd, px, fee, fsrc = sell_fill(pos["qty"], mid)
        if level is not None:  # intrabar trigger replayed from candle high/low: fill at the level minus replay slip, using the measured cost
            cost_ratio = px / mid
            px = level * (1 - CFG["replay_slip"]) * min(cost_ratio, 1.0); usd = pos["qty"] * px - fee
        pnl = usd - pos["cost_usd"]
        s["cash"] += usd; s["realized_total"] += pnl
        trade_log(iso(), "SELL", SYM, f"{pos['qty']:.6f}", f"{px:.4f}", f"{fee:.5f}", f"{pnl:.5f}", f"{s['cash']:.4f}", f"{reason} [{fsrc}]")
        s["cooldown_until"] = time.time() + CFG["cooldown_s"]
        del s["positions"][SYM]; pos = None; notes.append(f"SELL {reason} pnl={pnl:+.4f}")

    # --- manage open position ---
    if pos:
        since = [x for x in c if x[0] >= pos["entry_ts"]]   # only candles that opened after entry (entry candle holds pre-entry range)
        hi = max([x[2] for x in since] + [mid]); lo = min([x[3] for x in since] + [mid])  # plus the live price
        pos["peak"] = max(pos.get("peak", pos["entry"]), hi)
        be_px = pos["entry"] * (1 + 2 * (pos["cost_pct"]))
        if pos["peak"] >= pos["entry"] * (1 + pos["a"] * CFG["be_atr"]): pos["stop"] = max(pos["stop"], be_px)
        if lo <= pos["stop"]: close_pos("stop" if pos["stop"] < pos["entry"] else "breakeven-lock stop", pos["stop"])
        elif hi >= pos["tp"]: close_pos("take-profit", pos["tp"])
        elif closed[-1][4] < ema_s and not (time.time() - pos["entry_ts"] < 900): close_pos("trend break (close<EMA21)")
        elif time.time() - pos["entry_ts"] >= CFG["max_hold_s"]: close_pos("time stop 8h")
    mark = (pos["qty"] * mid if pos else 0.0)
    equity = s["cash"] + mark
    s["day_pnl"] = equity - s["day_start_equity"]
    if not s["halted"] and s["day_pnl"] <= -CFG["daily_loss_limit"]:
        s["halted"] = True; s["halt_reason"] = f"daily loss {s['day_pnl']:.2f} <= -{CFG['daily_loss_limit']}"; notes.append("HALT " + s["halt_reason"])
        if pos: close_pos("daily-loss halt flatten"); equity = s["cash"]
    # --- entry ---
    blocked = "KILL file" if os.path.exists(KILL) else ("halted: " + s["halt_reason"] if s["halted"] else None)
    if not blocked and time.time() < s["cooldown_until"]: blocked = "cooldown"
    if pos: blocked = "in position"
    if not blocked:
        if len(closed) < 40: blocked = "not enough candles"
        else:
            hh = max(x[2] for x in closed[-1 - CFG["breakout"]:-1])
            signal = ema_f > ema_s and cl[-1] > ema_f and cl[-1] > hh
            notes.append(f"signal={signal} close={cl[-1]:.2f} ema9={ema_f:.2f} ema21={ema_s:.2f} brk={hh:.2f} atr%={a*100:.2f}")
            if signal and s["cash"] >= CFG["trade_usd"]:
                qty, px, fee, fsrc = buy_fill(CFG["trade_usd"], mid)
                # round-trip cost from live quotes: buy exec vs mid, plus matching sell exec vs mid, plus 2 network fees
                _, spx, _, _ = sell_fill(qty, mid)
                cost_pct = max((px / mid - 1) + (1 - spx / mid), 0) + 2 * fee / CFG["trade_usd"]
                if cost_pct > CFG["max_cost"]: notes.append(f"skip: round-trip cost {cost_pct*100:.2f}% too high")
                elif tp_pct < CFG["cost_mult"] * cost_pct: notes.append(f"skip: expected move {tp_pct*100:.2f}% < {CFG['cost_mult']}x cost {cost_pct*100:.2f}%")
                else:
                    s["cash"] -= CFG["trade_usd"]
                    s["positions"][SYM] = dict(qty=qty, entry=px, entry_ts=time.time(), peak=px, a=a, cost_usd=CFG["trade_usd"], cost_pct=cost_pct / 2,
                                               tp=px * (1 + tp_pct), stop=px * (1 - sl_pct), src=fsrc)
                    trade_log(iso(), "BUY", SYM, f"{qty:.6f}", f"{px:.4f}", f"{fee:.5f}", "", f"{s['cash']:.4f}",
                              f"trend breakout tp={tp_pct*100:.2f}% sl={sl_pct*100:.2f}% rt_cost={cost_pct*100:.2f}% [{fsrc}]")
                    notes.append(f"BUY {qty:.5f} SOL @ {px:.3f}"); pos = s["positions"][SYM]
            elif signal: notes.append("signal but no cash")
    # mark-to-market = what a sell quote would return (executable value), else mid less assumed cost
    equity = s["cash"]
    if pos:
        try: out, _ = jup_quote(SOL, USDC, int(pos["qty"] * 1e9)); equity += out / 1e6 - net_fee_usd(mid)
        except Exception: equity += pos["qty"] * mid * (1 - CFG["fallback_side_cost"])
    s["equity"] = round(equity, 6); s["last_pass_ts"] = time.time(); s["mode"] = "paper"
    csv_append(EQUITY, ["time_sast", "equity", "cash", "open", "sol_price"], [iso(), f"{equity:.5f}", f"{s['cash']:.5f}", 1 if pos else 0, f"{mid:.3f}"])
    save_state(s)
    print(f"[{iso()}] PAPER pass data={src} SOL=${mid:.3f} equity=${equity:.4f} day_pnl={s['day_pnl']:+.4f} blocked={blocked}")
    for n in notes: print("  " + n)
    return 0
if __name__ == "__main__": sys.exit(main())
