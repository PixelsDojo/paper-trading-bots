#!/usr/bin/env python3
"""Leaderboard for all PAPER bots in bots/*/bot.json. Prints a side-by-side table and appends one row per bot to leaderboard.csv.
Equity = cash + open positions marked at best bid (public API, no keys). Max drawdown = peak-to-trough of the bot's equity.csv if it has one,
otherwise of its own equity history in leaderboard.csv (so it improves with every run)."""
import csv, glob, json, os, sys, time, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bitrue_client as b
TZ = dt.timezone(dt.timedelta(hours=2)); LB = os.path.join(HERE, "leaderboard.csv")
COLS = ["time_sast", "bot", "equity", "return_pct", "closed_trades", "win_rate_pct", "fees_paid", "max_drawdown_pct", "open_positions"]

def bid(sym):
    d = b._get("/api/v1/depth", {"symbol": sym, "limit": 5}); return float(d["bids"][0][0])
def max_dd(series):
    peak, dd = 0.0, 0.0
    for e in series:
        peak = max(peak, e)
        if peak: dd = max(dd, (peak - e) / peak)
    return dd * 100
def hist(bot):
    if not os.path.exists(LB): return []
    return [float(r["equity"]) for r in csv.DictReader(open(LB)) if r["bot"] == bot]
def evaluate(folder):
    m = json.load(open(os.path.join(folder, "bot.json"))); rp = lambda p: os.path.normpath(os.path.join(folder, p)) if p else None
    st = json.load(open(rp(m["state"]))); pos = st.get("positions", {})
    eq = st["equity"] if m.get("equity_from_state") else st["cash"] + sum(p["qty"] * bid(sym) for sym, p in pos.items())  # on-chain bots mark themselves
    sells = fees = 0; wins = 0; tf = rp(m["trades"])
    if tf and os.path.exists(tf):
        for r in csv.DictReader(open(tf)):
            fees += float(r["fee_usd"] or 0)
            if r["action"] in ("SELL", "SELL_HALF"):
                sells += 1; wins += float(r["pnl_usd"]) > 0
    series = []
    ef = rp(m.get("equity"))
    if ef and os.path.exists(ef): series = [float(r["equity"]) for r in csv.DictReader(open(ef))]
    else: series = hist(m["name"])
    series = [m["start_equity"]] + series + [eq]
    return dict(bot=m["name"], title=m.get("title", m["name"]), equity=eq, ret=(eq / m["start_equity"] - 1) * 100, trades=sells,
                win=(wins / sells * 100 if sells else None), fees=fees, dd=max_dd(series), open=len(pos))

def ticker_line():
    """Freshness of the self-ticking dispatcher (ticker_status.json). Alive if heartbeat < 15 min old."""
    p = os.path.join(HERE, "ticker_status.json")
    if not os.path.exists(p): return "Ticker: no heartbeat file yet."
    try:
        st = json.load(open(p)); hb = st["heartbeat_sast"]
        age = (dt.datetime.now(TZ) - dt.datetime.fromisoformat(hb)).total_seconds() / 60
    except Exception: return "Ticker: heartbeat unreadable."
    line = f"Ticker: {'ALIVE' if age < 15 else 'STALE'} (last heartbeat {hb} SAST, {age:.0f} min ago"
    ld = st.get("last_dispatch_sast", {})
    if ld: line += "; last dispatch " + ", ".join(f"{k} {v[11:16]}" for k, v in sorted(ld.items()))
    return line + ")."

def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(HERE, "bots", "*", "bot.json"))):
        try: rows.append(evaluate(os.path.dirname(f)))
        except Exception as e: print(f"[skip {f}: {type(e).__name__}: {e}]")
    rows.sort(key=lambda r: -r["ret"])  # sorted by return % (bots start with different balances)
    ts = dt.datetime.now(TZ).isoformat(timespec="seconds")
    new = not os.path.exists(LB)
    with open(LB, "a", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(COLS)
        for r in rows:
            w.writerow([ts, r["bot"], round(r["equity"], 5), round(r["ret"], 4), r["trades"], "" if r["win"] is None else round(r["win"], 1), round(r["fees"], 5), round(r["dd"], 4), r["open"]])
    md = [f"# Paper leaderboard (practice money only)", "", f"Updated {ts} SAST. Sorted by return %. Equity = cash + open positions at best bid (on-chain bots: executable sell quote). No real money, no keys.", "",
          "| # | Bot | Equity $ | Return | Closed trades | Win % | Fees $ | Max DD % | Open |", "|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        md.append(f"| {i} | {r['title']} | {r['equity']:.4f} | {r['ret']:+.2f}% | {r['trades']} | {'n/a' if r['win'] is None else format(r['win'], '.0f') + '%'} | {r['fees']:.4f} | {r['dd']:.2f} | {r['open']} |")
    tline = ticker_line()
    if tline: md += ["", tline]
    open(os.path.join(HERE, "leaderboard.md"), "w").write("\n".join(md) + "\n")
    print(f"PAPER LEADERBOARD  {ts} SAST   (practice money only)")
    hdr = f"{'#':<2} {'bot':<28}{'equity':>10}{'return':>9}{'closed':>8}{'win%':>7}{'fees $':>9}{'maxDD%':>8}{'open':>6}"
    print(hdr); print("-" * len(hdr))
    for i, r in enumerate(rows, 1):
        print(f"{i:<2} {r['title'][:27]:<28}{r['equity']:>10.4f}{r['ret']:>+8.2f}%{r['trades']:>8}{('n/a' if r['win'] is None else f'{r['win']:.0f}%'):>7}{r['fees']:>9.4f}{r['dd']:>8.2f}{r['open']:>6}")

if __name__ == "__main__": main()
