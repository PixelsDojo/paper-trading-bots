#!/usr/bin/env python3
"""[GitHub Actions 15-minute-pass version] Bot 4: "Degen (bot 4 memecoins)" PAPER-ONLY Solana meme-coin momentum bot for Lizzy.
No keys, no wallet, no transactions. Public no-key data only: Jupiter lite API (token stats/audit via tokens/v2, swap quotes via swap/v1).

UNIVERSE (rebuilt every pass from Jupiter tokens/v2 toptraded 1h/6h/24h + toporganicscore 1h/24h), then FILTERS to avoid obvious rugs:
  meme-ish      has tag 'meme' or 'launchpad'; and NOT tagged major/stable/stocks/rwa/xstocks/equities/defi/lst/wrapped/bridged/backpack
  verified      Jupiter isVerified = true (verified/strict list)
  authorities   audit.mintAuthorityDisabled AND audit.freezeAuthorityDisabled are both explicitly true (unknown/None = skip)
  liquidity     >= $250,000        age (firstPool) >= 24h        24h volume (buy+sell) >= $250,000
  concentration devBalancePercentage <= 20 (if reported)
STRATEGY (momentum, 15-min passes, long-only, hold USDC when flat):
  ENTRY  1h price change >= +4% AND 5m price change > 0 (still rising) AND 6h change <= +60% (not a blown-off top)
         AND 1h volume >= 1.8x the 6h average hourly volume (rising volume) AND 1h buy share >= 55% AND net buyers > 0.
  COST   real Jupiter quotes: buy $1 USDC->token, sell the same tokens straight back. Round-trip cost = 1 - proceeds + 2 swap network costs
         (0.000005 SOL base + 0.0001 SOL priority fee per swap, paid in SOL). Trade only if round-trip cost <= 3% and take-profit >= 3x cost.
  EXIT   hard stop -6% | take-profit +12% | trailing stop 4% below the peak once +5% is reached | max hold 6h | KILL/halt flatten.
         Exits are filled at the live Jupiter SELL quote at pass time (so gaps through the stop are paid for, no optimistic fills).
LIMITS $1 per trade, max 3 open positions, halt for the day at -$1.50 equity vs start-of-day (flatten + no entries until next day),
       KILL file in this folder blocks entries (exits stay allowed), 2h cooldown per token after an exit.
LIVE   LIVE=false by default. live_swap is a disabled stub; with LIVE=true the bot refuses to run. Never reads any key.
Usage: python3 degen_bot.py [--reset-halt]"""
import csv, json, os, sys, time, urllib.parse, urllib.request, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
STATE, TRADES, EQUITY, KILL = P("state.json"), P("trades.csv"), P("equity.csv"), P("KILL")
TZ = dt.timezone(dt.timedelta(hours=2))
SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
LIVE = os.environ.get("LIVE", "false").strip().lower() == "true"
JUP_Q = "https://lite-api.jup.ag/swap/v1/quote"
JUP_T = "https://lite-api.jup.ag/tokens/v2/"
CFG = dict(
    start_usd=11.0, trade_usd=1.0, max_positions=3, daily_loss_limit=1.5, slippage_bps=100,
    base_fee_sol=0.000005, prio_fee_sol=0.0001, fallback_sol_price=60.0,
    min_liq=250_000, min_age_h=24, min_vol24=250_000, max_dev_pct=20,
    chg1h_min=4.0, chg6h_max=60.0, vol_ratio_min=1.8, buy_share_min=0.55,
    max_cost=0.03, cost_mult=3.0, stop=0.06, tp=0.12, trail_on=0.05, trail=0.04, max_hold_s=6 * 3600, cooldown_s=2 * 3600, max_new_per_pass=2,
)
BAD_TAGS = {"major", "stable", "stocks", "rwa", "xstocks", "equities", "defi", "lst", "lrt", "wrapped", "bridged", "backpack", "etf", "yb", "jup-lend-earn"}
FEEDS = ["toptraded/1h", "toptraded/6h", "toptraded/24h", "toporganicscore/1h", "toporganicscore/24h"]

def now(): return dt.datetime.now(TZ)
def iso(): return now().isoformat(timespec="seconds")
def http(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "paper-trading-bots/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode())

def universe():
    """-> (list of candidate token dicts passing all filters, counts dict)"""
    seen, errs = {}, 0
    for f in FEEDS:
        try:
            for t in http(f"{JUP_T}{f}?limit=100"): seen[t["id"]] = t
        except Exception: errs += 1
    if not seen: raise RuntimeError("no token feed reachable")
    out = []; t_now = dt.datetime.now(dt.timezone.utc)
    for t in seen.values():
        tags = set(t.get("tags") or []); a = t.get("audit") or {}; s24 = t.get("stats24h") or {}
        if not (tags & {"meme", "launchpad"}) or (tags & BAD_TAGS): continue
        if not t.get("isVerified"): continue
        if a.get("mintAuthorityDisabled") is not True or a.get("freezeAuthorityDisabled") is not True: continue
        if (t.get("liquidity") or 0) < CFG["min_liq"]: continue
        if (a.get("devBalancePercentage") or 0) > CFG["max_dev_pct"]: continue
        if ((s24.get("buyVolume") or 0) + (s24.get("sellVolume") or 0)) < CFG["min_vol24"]: continue
        try: age_h = (t_now - dt.datetime.fromisoformat(t["firstPool"]["createdAt"].replace("Z", "+00:00"))).total_seconds() / 3600
        except Exception: continue
        if age_h < CFG["min_age_h"]: continue
        out.append(t)
    return out, dict(feed_tokens=len(seen), feed_errors=errs, passed=len(out))

def momentum(t):
    """-> (signal bool, score, why)"""
    s5, s1, s6 = t.get("stats5m") or {}, t.get("stats1h") or {}, t.get("stats6h") or {}
    c1, c5, c6 = s1.get("priceChange") or 0, s5.get("priceChange") or 0, s6.get("priceChange") or 0
    v1 = (s1.get("buyVolume") or 0) + (s1.get("sellVolume") or 0); v6 = (s6.get("buyVolume") or 0) + (s6.get("sellVolume") or 0)
    ratio = v1 / (v6 / 6) if v6 else 0
    share = (s1.get("buyVolume") or 0) / v1 if v1 else 0
    ok = c1 >= CFG["chg1h_min"] and c5 > 0 and c6 <= CFG["chg6h_max"] and ratio >= CFG["vol_ratio_min"] and share >= CFG["buy_share_min"] and (s1.get("numNetBuyers") or 0) > 0
    return ok, c1 * min(ratio, 5), f"1h={c1:+.1f}% 5m={c5:+.1f}% 6h={c6:+.1f}% volx={ratio:.1f} buy={share*100:.0f}%"

def quote(inp, out, amount):
    q = urllib.parse.urlencode(dict(inputMint=inp, outputMint=out, amount=int(amount), slippageBps=CFG["slippage_bps"]))
    d = http(f"{JUP_Q}?{q}"); return int(d["outAmount"]), float(d.get("priceImpactPct") or 0)
def sol_price():
    try: out, _ = quote(USDC, SOL, 1_000_000); return 1e6 / out * 1e3   # USDC per SOL: 1 USDC buys out/1e9 SOL
    except Exception: return CFG["fallback_sol_price"]
def net_fee_usd(solp): return (CFG["base_fee_sol"] + CFG["prio_fee_sol"]) * solp

def live_swap(*_a, **_k):
    """DISABLED STUB. Real signing is intentionally NOT implemented. To go live later (only with Lizzy's okay): fund the wallet,
    add repo secret SOLANA_PRIVATE_KEY, set LIVE=true in the workflow, implement Jupiter /swap + sign here. Key is read only when LIVE=true."""
    if not LIVE: raise RuntimeError("live_swap called while LIVE=false")
    if not os.environ.get("SOLANA_PRIVATE_KEY"): raise RuntimeError("LIVE=true but SOLANA_PRIVATE_KEY secret missing")
    raise NotImplementedError("live signing not implemented yet (stub)")

def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    eq = CFG["start_usd"]
    return dict(cash=eq, positions={}, day=str(now().date()), day_start_equity=eq, day_pnl=0.0, halted=False, halt_reason="",
                realized_total=0.0, start_equity=eq, equity=eq, cooldowns={}, last_pass_ts=0, mode="paper")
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
    s = load_state(); notes = []
    if "--reset-halt" in sys.argv: s["halted"] = False; s["halt_reason"] = ""
    today = str(now().date())
    solp = sol_price(); fee = net_fee_usd(solp)
    cands, ucount = universe()
    by_id = {t["id"]: t for t in cands}
    t_unix = time.time()

    def sell_value(mint, p):
        """executable USDC for the whole position, after network cost; None if no quote"""
        try: out, _ = quote(mint, USDC, int(p["qty_raw"])); return out / 1e6 - fee
        except Exception: return None

    # mark / manage open positions at the live sell quote
    for mint, p in list(s["positions"].items()):
        val = sell_value(mint, p); src = "jupiter"
        if val is None:
            if t_unix - p.get("last_ok_ts", p["entry_ts"]) > 3 * 3600 and p.get("mark", 0) > 0: val, src = p["mark"] * 0.9, "stale-haircut"
            else: notes.append(f"{p['sym']}: no sell quote, holding at last mark"); continue
        else: p["last_ok_ts"] = t_unix
        p["mark"] = val; p["peak"] = max(p.get("peak", val), val)
        ret = val / p["cost_usd"] - 1; peak_ret = p["peak"] / p["cost_usd"] - 1
        reason = None
        if ret <= -CFG["stop"]: reason = f"hard stop {ret*100:+.1f}%"
        elif ret >= CFG["tp"]: reason = f"take-profit {ret*100:+.1f}%"
        elif peak_ret >= CFG["trail_on"] and val <= p["peak"] * (1 - CFG["trail"]): reason = f"trailing stop (peak {peak_ret*100:+.1f}%, now {ret*100:+.1f}%)"
        elif t_unix - p["entry_ts"] >= CFG["max_hold_s"]: reason = "max hold 6h"
        if reason:
            pnl = val - p["cost_usd"]; s["cash"] += val; s["realized_total"] += pnl
            trade_log(iso(), "SELL", p["sym"] + "-USDC", f"{p['qty']:.6f}", f"{val / p['qty']:.8f}", f"{fee:.5f}", f"{pnl:.5f}", f"{s['cash']:.4f}", f"{reason} [{src}]")
            s["cooldowns"][mint] = t_unix + CFG["cooldown_s"]; del s["positions"][mint]; notes.append(f"SELL {p['sym']} {reason} pnl={pnl:+.4f}")
    def equity_now(): return s["cash"] + sum(p.get("mark", p["cost_usd"]) for p in s["positions"].values())
    equity = equity_now()
    if s["day"] != today: s.update(day=today, day_start_equity=equity, day_pnl=0.0, halted=False, halt_reason="")
    s["day_pnl"] = equity - s["day_start_equity"]
    if not s["halted"] and s["day_pnl"] <= -CFG["daily_loss_limit"]:
        s["halted"] = True; s["halt_reason"] = f"daily loss {s['day_pnl']:.2f} <= -{CFG['daily_loss_limit']}"; notes.append("HALT " + s["halt_reason"])
        for mint, p in list(s["positions"].items()):
            val = p.get("mark", p["cost_usd"]); pnl = val - p["cost_usd"]; s["cash"] += val; s["realized_total"] += pnl
            trade_log(iso(), "SELL", p["sym"] + "-USDC", f"{p['qty']:.6f}", f"{val / p['qty']:.8f}", f"{fee:.5f}", f"{pnl:.5f}", f"{s['cash']:.4f}", "daily-loss halt flatten [last mark]")
            del s["positions"][mint]
    # entries
    blocked = "KILL file" if os.path.exists(KILL) else ("halted: " + s["halt_reason"] if s["halted"] else None)
    if not blocked and len(s["positions"]) >= CFG["max_positions"]: blocked = "max positions"
    if not blocked and s["cash"] < CFG["trade_usd"]: blocked = "no cash"
    sigs = []
    for t in cands:
        ok, score, why = momentum(t)
        if ok and t["id"] not in s["positions"] and s["cooldowns"].get(t["id"], 0) < t_unix: sigs.append((score, t, why))
    sigs.sort(key=lambda x: -x[0])
    notes.append(f"universe: {ucount['feed_tokens']} feed -> {ucount['passed']} pass filters; {len(sigs)} momentum signals; SOL=${solp:.2f}")
    new = 0
    if not blocked:
        for score, t, why in sigs:
            if new >= CFG["max_new_per_pass"] or len(s["positions"]) >= CFG["max_positions"] or s["cash"] < CFG["trade_usd"]: break
            try:
                out, impact = quote(USDC, t["id"], CFG["trade_usd"] * 1e6)
                back, _ = quote(t["id"], USDC, out)
            except Exception as e:
                notes.append(f"skip {t['symbol']}: quote failed ({type(e).__name__})"); continue
            cost = (CFG["trade_usd"] - back / 1e6) + 2 * fee; cost_pct = cost / CFG["trade_usd"]
            if cost_pct > CFG["max_cost"]: notes.append(f"skip {t['symbol']}: round-trip cost {cost_pct*100:.2f}% too high"); continue
            if CFG["tp"] < CFG["cost_mult"] * cost_pct: notes.append(f"skip {t['symbol']}: tp {CFG['tp']*100:.0f}% < {CFG['cost_mult']}x cost {cost_pct*100:.2f}%"); continue
            dec = int(t.get("decimals") or 0); qty = out / 10 ** dec
            val0 = back / 1e6 - fee   # executable value right now (what we'd get selling immediately)
            s["cash"] -= CFG["trade_usd"]
            s["positions"][t["id"]] = dict(sym=t["symbol"], qty=qty, qty_raw=out, entry_px=CFG["trade_usd"] / qty, cost_usd=CFG["trade_usd"], entry_ts=t_unix,
                                           mark=val0, peak=val0, last_ok_ts=t_unix)
            trade_log(iso(), "BUY", t["symbol"] + "-USDC", f"{qty:.6f}", f"{CFG['trade_usd'] / qty:.8f}", f"{fee:.5f}", "", f"{s['cash']:.4f}",
                      f"momentum {why} rt_cost={cost_pct*100:.2f}% impact={impact*100:.2f}% [jupiter]")
            notes.append(f"BUY {t['symbol']} ${CFG['trade_usd']} ({why}) rt_cost={cost_pct*100:.2f}%"); new += 1
    equity = equity_now()
    s["day_pnl"] = equity - s["day_start_equity"]; s["equity"] = round(equity, 6); s["last_pass_ts"] = t_unix; s["mode"] = "paper"
    s["cooldowns"] = {k: v for k, v in s["cooldowns"].items() if v > t_unix}
    csv_append(EQUITY, ["time_sast", "equity", "cash", "open", "sol_price"], [iso(), f"{equity:.5f}", f"{s['cash']:.5f}", len(s["positions"]), f"{solp:.3f}"])
    save_state(s)
    print(f"[{iso()}] PAPER pass equity=${equity:.4f} cash=${s['cash']:.4f} open={len(s['positions'])} day_pnl={s['day_pnl']:+.4f} blocked={blocked}")
    for n in notes: print("  " + n)
    return 0
if __name__ == "__main__": sys.exit(main())
