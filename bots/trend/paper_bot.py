#!/usr/bin/env python3
"""[GitHub Actions single-pass version] Paper-trading bot for Lizzy (Starter plan v1, adapted to Bitrue spot). No AI decides trades: fixed rules only.
Usage:  python3 paper_bot.py            (paper, one pass; safe, default)
        python3 paper_bot.py --reset-halt
Secrets are never read here in paper mode."""
import csv, json, math, os, sys, time, datetime as dt
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import bitrue_client as b

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "paper_state.json")
LOG = os.path.join(HERE, "paper_trades.csv")
SIGNALS = os.path.join(HERE, "paper_signals.csv")
KILL = os.path.join(HERE, "KILL")

CFG = dict(
    symbols=["ETHUSDT", "SOLUSDT", "XRPUSDT"],   # BTCUSDT dropped: min qty 0.0001 BTC is ~$4.8, over the $1 cap
    paper_start_usd=39.52,       # matches her real Bitrue spot USDT on 8 Dec 2026
    max_trade_usd=1.0,           # plan v1: max $1 per trade (Bitrue min order is $1, so exactly the minimum)
    max_positions=2,
    daily_loss_limit_usd=1.50,
    max_consecutive_losses=3,
    stop_loss_pct=0.15,
    take_half_pct=0.40,
    fee_rate=0.00098,            # Bitrue spot 0.098% per side (BTC/ETH/USDT pairs, published)
    fee_override={"XRPUSDT": 0.00196},   # XRP pairs 0.196% per Bitrue FAQ
    slippage_rate=0.0005,        # assumed 0.05% each way
    scale="1H", ema_fast=20, ema_slow=50, klines=120,
)
TZ = dt.timezone(dt.timedelta(hours=2))  # SAST

def fr(sym): return CFG["fee_override"].get(sym, CFG["fee_rate"])
def now(): return dt.datetime.now(TZ)
def ema(vals, n):
    k = 2 / (n + 1); e = vals[0]
    for v in vals[1:]: e = v * k + e * (1 - k)
    return e

def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    return dict(cash=CFG["paper_start_usd"], positions={}, day=str(now().date()), day_pnl=0.0,
                consec_losses=0, halted=False, halt_reason="", realized_total=0.0)

def save_state(s): json.dump(s, open(STATE, "w"), indent=1)

def log(row):
    # idempotent: never write the same trade twice (same action/symbol/qty/price/pnl/cash_after), even if two passes ever overlapped
    if os.path.exists(LOG):
        key = [str(x) for x in row[1:8]]
        for r in csv.reader(open(LOG)):
            if r[1:8] == key: return
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["time_sast", "action", "symbol", "qty", "price", "fee_usd", "pnl_usd", "cash_after", "reason"])
        w.writerow(row)

def siglog(sym, price, ef, es, decision):
    new = not os.path.exists(SIGNALS)
    with open(SIGNALS, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["time_sast", "symbol", "price", "ema_fast", "ema_slow", "decision"])
        w.writerow([now().isoformat(timespec="seconds"), sym, price, round(ef, 4), round(es, 4), decision])

def rules(info):
    out = {}
    for s in info["symbols"]:
        if s["symbol"].upper() in CFG["symbols"]:
            lot = [f for f in s["filters"] if f["filterType"] == "LOT_SIZE"][0]
            out[s["symbol"].upper()] = dict(min_qty=float(lot["minQty"]), min_val=float(lot["minVal"]), step=float(lot["stepSize"]), status=s["status"])
    return out

def buy_qty(price, r):
    usd = max(CFG["max_trade_usd"], r["min_val"])      # min-order if larger than the cap
    q = math.ceil(usd / price / r["step"] - 1e-9) * r["step"]
    q = max(q, r["min_qty"])
    return round(q, 8)

def main():
    args = sys.argv[1:]
    if "--live" in args: sys.exit("Paper only. There is no live mode in this repo.")
    s = load_state()
    if "--reset-halt" in args:
        s.update(halted=False, halt_reason="", consec_losses=0); save_state(s); print("halt cleared"); return
    today = str(now().date())
    if s["day"] != today: s["day"], s["day_pnl"] = today, 0.0
    info = b.exchange_info(); R = rules(info)
    entries_blocked = None
    if os.path.exists(KILL): entries_blocked = "KILL file present"
    elif s["halted"]: entries_blocked = "halted: " + s["halt_reason"]
    elif s["day_pnl"] <= -CFG["daily_loss_limit_usd"]: entries_blocked = "daily loss limit"
    for sym in CFG["symbols"]:
        r = R.get(sym)
        if not r or r["status"] != "TRADING":
            siglog(sym, 0, 0, 0, "skip: not trading"); continue
        kl = b.klines(sym, CFG["scale"], CFG["klines"])["data"]
        closes = [float(k["c"]) for k in kl]
        price = b.ticker_price(sym)
        ef, es = ema(closes, CFG["ema_fast"]), ema(closes, CFG["ema_slow"])
        pos = s["positions"].get(sym)
        if pos:  # manage open position
            pnl_pct = price / pos["entry"] - 1
            reason = None
            if pnl_pct <= -CFG["stop_loss_pct"]: reason = "stop -15%"
            elif ef < es: reason = "trend exit (EMA fast < slow)"
            elif pnl_pct >= CFG["take_half_pct"] and not pos.get("half"):
                q = round(pos["qty"] / 2, 8); sp = price * (1 - CFG["slippage_rate"]); fee = q * sp * fr(sym)
                pnl = q * (sp - pos["entry"]) - fee - pos["entry_fee"] / 2
                s["cash"] += q * sp - fee; pos["qty"] -= q; pos["half"] = True; pos["entry_fee"] /= 2
                s["day_pnl"] += pnl; s["realized_total"] += pnl
                log([now().isoformat(timespec="seconds"), "SELL_HALF", sym, q, round(sp, 6), round(fee, 6), round(pnl, 6), round(s["cash"], 4), "take half +40%"])
                siglog(sym, price, ef, es, "sell half"); continue
            if reason:
                sp = price * (1 - CFG["slippage_rate"]); fee = pos["qty"] * sp * fr(sym)
                pnl = pos["qty"] * (sp - pos["entry"]) - fee - pos["entry_fee"]
                s["cash"] += pos["qty"] * sp - fee; del s["positions"][sym]
                s["day_pnl"] += pnl; s["realized_total"] += pnl
                s["consec_losses"] = s["consec_losses"] + 1 if pnl < 0 else 0
                log([now().isoformat(timespec="seconds"), "SELL", sym, pos["qty"], round(sp, 6), round(fee, 6), round(pnl, 6), round(s["cash"], 4), reason])
                siglog(sym, price, ef, es, "sell: " + reason)
                if s["consec_losses"] >= CFG["max_consecutive_losses"]:
                    s["halted"], s["halt_reason"] = True, "3 losses in a row"
                continue
            siglog(sym, price, ef, es, f"hold ({pnl_pct*100:.2f}%)"); continue
        # no position: entry rule
        bullish = ef > es and price > ef
        if not bullish: siglog(sym, price, ef, es, "no signal"); continue
        if entries_blocked: siglog(sym, price, ef, es, "signal blocked: " + entries_blocked); continue
        if len(s["positions"]) >= CFG["max_positions"]: siglog(sym, price, ef, es, "signal blocked: max positions"); continue
        q = buy_qty(price, r); bp = price * (1 + CFG["slippage_rate"]); cost = q * bp; fee = cost * fr(sym)
        if cost > CFG["max_trade_usd"] * 1.5:
            siglog(sym, price, ef, es, f"signal blocked: min order costs ${cost:.2f} > cap"); continue
        if cost + fee > s["cash"]: siglog(sym, price, ef, es, "signal blocked: not enough paper cash"); continue
        s["cash"] -= cost + fee
        s["positions"][sym] = dict(qty=q, entry=bp, entry_fee=fee, time=now().isoformat(timespec="seconds"))
        log([now().isoformat(timespec="seconds"), "BUY", sym, q, round(bp, 6), round(fee, 6), 0, round(s["cash"], 4), f"trend: EMA{CFG['ema_fast']}>EMA{CFG['ema_slow']} on {CFG['scale']}, cost ${cost:.3f}"])
        siglog(sym, price, ef, es, "BUY")
    # mark-to-market summary
    mtm = s["cash"] + sum(p["qty"] * b.ticker_price(k) for k, p in s["positions"].items())
    save_state(s)
    print(f"[{now().strftime('%Y-%m-%d %H:%M')} SAST] PAPER equity ${mtm:.4f} (start ${CFG['paper_start_usd']}), cash ${s['cash']:.4f}, open {list(s['positions'])}")
    print(f"day_pnl ${s['day_pnl']:.4f}, consec_losses {s['consec_losses']}, halted={s['halted']}, entries_blocked={entries_blocked}")
    print("logs: " + LOG + " | " + SIGNALS)

if __name__ == "__main__":
    try: main()
    except b.BitrueError as e: sys.exit(f"data error (no action taken): {e}")
