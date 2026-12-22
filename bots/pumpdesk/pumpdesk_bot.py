#!/usr/bin/env python3
"""Bot 5: "Desk (bot 5 pumpfun memory)" PAPER-ONLY. Built from the "Grok finds. Memory remembers. Rules decide. I sign." desk idea
(@0xGull's X article "How to Connect Grok Bot to All Your Trading Platforms"), rebuilt on FREE public data only.
No keys, no wallet, no transactions. LIVE is a disabled stub. Seats (all in this one script, nothing skips a seat):
  SCOUT    new pump.fun launches from Jupiter lite tokens/v2/recent (free; GMGN needs a key so it is NOT used)
  FILTER   hard checks, one fail = dead: mint/freeze authority, dev holds >20%, top holders >=40%, serial launcher (devMints>=5),
           already +140% in the first hour, too few holders / too little liquidity
  MEMORY   a growing file (memory.json) of LOSS records. Each candidate is compared to every record: match 0-100.
           match >=80 SKIP | 60-79 WATCH (recheck in 10 min, second watch = SKIP) | <60 CLEAR. Same dev wallet as a recorded loss = 100.
           Memory can only say no; it never changes size. Fewer than MEM_MIN records = "no memory is not a yes" -> SKIP.
           Records come from (a) every launch we watched that dumped 50%+ within 60 min of evaluation ("virtual loss") and
           (b) every real paper loss. A missing field is stored as null, never guessed.
  EXECUTOR $1 per trade (fixed, our limit), stop -6% set before entry, real Jupiter quotes both ways
  RISK     trail 5% below peak once +12%, never average down, no re-entry in the same token for 30 min after a stop,
           desk pauses 30 min after 3 losing trades in a row, halt for the day at -$1.50, KILL file blocks entries, max 3 open, max hold 90 min
  LOGGER   skips.csv: one line for every skip/watch/buy/sell with the reason; kills are counted per pass in kills.csv
  HONESTY  honesty.md rebuilt every pass: for every MEMORY skip, what did the coin do next 60 min (dumped 50%+ / flat / up 2x+)
Usage: python3 pumpdesk_bot.py [--reset-halt]    env DESK_PASS_S (default 270) = how long one pass keeps polling"""
import csv, json, math, os, sys, time, urllib.parse, urllib.request, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
STATE, TRADES, EQUITY, KILL = P("state.json"), P("trades.csv"), P("equity.csv"), P("KILL")
WATCH, MEMORY, SKIPS, KILLS, HONESTY = P("watch.json"), P("memory.json"), P("skips.csv"), P("kills.csv"), P("honesty.md")
TZ = dt.timezone(dt.timedelta(hours=2))
SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
LIVE = os.environ.get("LIVE", "false").strip().lower() == "true"
JUP_Q = "https://lite-api.jup.ag/swap/v1/quote"
JUP_T = "https://lite-api.jup.ag/tokens/v2/"
PASS_S = float(os.environ.get("DESK_PASS_S", "270")); TICK_S = float(os.environ.get("DESK_TICK_S", "30"))
SC = float(os.environ.get("DESK_TIME_SCALE", "1"))          # test only: shrink all minute-based windows
CFG = dict(
    start_usd=11.0, trade_usd=1.0, max_positions=3, daily_loss_limit=1.5, slippage_bps=100,
    base_fee_sol=0.000005, prio_fee_sol=0.0001, fallback_sol_price=60.0,
    eval_min_s=8 * 60 * SC, eval_max_s=30 * 60 * SC, horizon_s=60 * 60 * SC,          # evaluate coins 8-30 min old; judge the outcome 60 min later
    min_holders=30, min_liq=3000, max_dev_pct=20, max_top10=40, max_dev_mints=5, max_chased=140.0,
    gate_skip=80, gate_watch=60, recheck_s=10 * 60 * SC, mem_min=int(os.environ.get("DESK_MEM_MIN", "30")), mem_cap=900, dump=-50.0, up2x=100.0,
    max_cost=0.05, max_impact=0.03, stop=0.06, trail_on=0.12, trail=0.05, max_hold_s=90 * 60 * SC,
    cooldown_s=30 * 60 * SC, pause_s=30 * 60 * SC, pause_after=3, max_new_per_tick=1, watch_cap=450, skips_keep=2500,
    buy_share_min=0.55,
)

def now(): return dt.datetime.now(TZ)
def iso(): return now().isoformat(timespec="seconds")
def http(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "paper-trading-bots/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode())
def jload(path, default):
    try: return json.load(open(path))
    except Exception: return default
def jsave(path, obj, **kw):
    json.dump(obj, open(path + ".tmp", "w"), **kw); os.replace(path + ".tmp", path)
def csv_append(path, header, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(header)
        w.writerow(row)
def trade_log(*row):
    if os.path.exists(TRADES) and any(r[1:8] == [str(x) for x in row[1:8]] for r in csv.reader(open(TRADES))): return
    csv_append(TRADES, ["time_sast", "action", "symbol", "qty", "price", "fee_usd", "pnl_usd", "cash_after", "reason"], row)
def skip_log(sym, mint, decision, reason): csv_append(SKIPS, ["time_sast", "symbol", "mint", "decision", "reason"], [iso(), sym, mint, decision, reason])

def quote(inp, out, amount):
    q = urllib.parse.urlencode(dict(inputMint=inp, outputMint=out, amount=int(amount), slippageBps=CFG["slippage_bps"]))
    d = http(f"{JUP_Q}?{q}"); return int(d["outAmount"]), float(d.get("priceImpactPct") or 0)
def sol_price():
    try: out, _ = quote(USDC, SOL, 1_000_000); return 1e6 / out * 1e3
    except Exception: return CFG["fallback_sol_price"]
def net_fee_usd(solp): return (CFG["base_fee_sol"] + CFG["prio_fee_sol"]) * solp

def live_swap(*_a, **_k):
    """DISABLED STUB. Real signing is intentionally NOT implemented. Going live later = Lizzy's okay + funded wallet + secret + real code."""
    if not LIVE: raise RuntimeError("live_swap called while LIVE=false")
    if not os.environ.get("SOLANA_PRIVATE_KEY"): raise RuntimeError("LIVE=true but SOLANA_PRIVATE_KEY secret missing")
    raise NotImplementedError("live signing not implemented yet (stub)")

# ---------- facts / FILTER / MEMORY ----------
def unix(s):
    try: return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception: return None
def facts(t, t_unix):
    """compact coin facts; a field the API does not give is None ('missing'), never guessed"""
    a = t.get("audit") or {}; s5 = t.get("stats5m") or {}; s1 = t.get("stats1h") or {}
    c = unix((t.get("firstPool") or {}).get("createdAt") or t.get("createdAt") or "")
    nb, ns = s5.get("numBuys"), s5.get("numSells"); bs = (nb / (nb + ns)) if nb is not None and ns is not None and (nb + ns) else None
    return dict(age_min=round((t_unix - c) / 60, 1) if c else None, mcap=t.get("mcap"), holders=t.get("holderCount"), liq=t.get("liquidity"),
                top10=a.get("topHoldersPercentage"), dev_pct=a.get("devBalancePercentage"), dev_mints=a.get("devMints"),
                chg1h=s1.get("priceChange"), chg5m=s5.get("priceChange"), buy_share5m=bs, net_buyers5m=s5.get("numNetBuyers"),
                mint_off=a.get("mintAuthorityDisabled"), freeze_off=a.get("freezeAuthorityDisabled"), px=t.get("usdPrice"), dev=t.get("dev"))

def filter_kill(f):
    """-> reason string if FILTER kills the coin, else None. One fail = dead."""
    if f["mint_off"] is not True or f["freeze_off"] is not True: return "authority_not_disabled"
    if f["px"] in (None, 0): return "no_price"
    if (f["liq"] or 0) < CFG["min_liq"]: return "thin_liquidity"
    if f["holders"] is None or f["holders"] < CFG["min_holders"]: return "few_holders"
    if (f["dev_pct"] or 0) > CFG["max_dev_pct"]: return "dev_holds_big"
    if (f["top10"] or 0) >= CFG["max_top10"]: return "top10_concentrated"
    if (f["dev_mints"] or 0) >= CFG["max_dev_mints"]: return "serial_dev"
    if (f["chg1h"] or 0) >= CFG["max_chased"]: return "chased_pump"
    return None

def pattern_of(f):
    """tag a loss with ONE pattern: the first that applies in this fixed order"""
    for name, bad in (("serial_dev", (f.get("dev_mints") or 0) >= 3), ("dev_holds_big", (f.get("dev_pct") or 0) > 10),
                      ("top10_concentrated", (f.get("top10") or 0) >= 30), ("chased_pump", (f.get("chg1h") or 0) >= 60),
                      ("thin_holders", (f.get("holders") or 999) < 60), ("sellers_in_control", (f.get("buy_share5m") or 1) < 0.5)):
        if bad: return name
    return "no_clear_pattern"

# feature -> (extractor, scale): distance for each feature is |a-b|/scale clipped to 1; match = 100*(1-mean/0.25) (so 80 = a near-twin)
FEATS = [("mcap", lambda f: math.log10(max(f.get("mcap") or 1, 1)), 1.5), ("holders", lambda f: math.log10(max(f.get("holders") or 1, 1)), 1.2),
         ("top10", lambda f: (f.get("top10") if f.get("top10") is not None else 25) / 100, 0.5), ("dev_pct", lambda f: (f.get("dev_pct") if f.get("dev_pct") is not None else 3) / 100, 0.3),
         ("dev_mints", lambda f: math.log10(1 + (f.get("dev_mints") or 0)), 1.5), ("chg1h", lambda f: max(-100, min(300, f.get("chg1h") or 0)) / 100, 4.0),
         ("buy_share5m", lambda f: f.get("buy_share5m") if f.get("buy_share5m") is not None else 0.5, 0.5)]
def match(f, rec):
    if f.get("dev") and rec.get("dev") == f["dev"]: return 100.0, "same dev wallet"
    ds = [min(1.0, abs(fn(f) - fn(rec["f"])) / sc) for _, fn, sc in FEATS]
    return max(0.0, 100 * (1 - (sum(ds) / len(ds)) / 0.25)), "feature twin"
def memory_check(f, mem):
    if len(mem) < CFG["mem_min"]: return None, None, f"memory has {len(mem)}/{CFG['mem_min']} records: no memory is not a yes"
    best = max(((match(f, r), r) for r in mem), key=lambda x: x[0][0])
    (sc, why), r = best
    return round(sc), r, f"closest {r['id']} ({r['pattern']}, {r['res']}) match={sc:.0f} [{why}]"

def decide(f, mem, item, t_unix):
    """-> (decision, reason).  decisions: KILL SKIP WATCH CLEAR"""
    k = filter_kill(f)
    if k: return "KILL", k
    sc, rec, why = memory_check(f, mem)
    if sc is None: return "SKIP", why
    if sc >= CFG["gate_skip"]: return "SKIP", why
    if sc >= CFG["gate_watch"]:
        if item.get("watch_ts") and t_unix - item["watch_ts"] >= CFG["recheck_s"]: return "SKIP", "second watch -> skip; " + why
        return "WATCH", why
    return "CLEAR", why

PATTERN_KILLS = {"dev_holds_big", "top10_concentrated", "serial_dev", "chased_pump"}   # kills that are real patterns (not just "too small to bother")
def usable_px(x):
    """True when x is a finite price we can divide by / compare."""
    try: return x is not None and float(x) > 0
    except (TypeError, ValueError): return False
def outcome_cat(ev_px, lo, hi, last):
    if not usable_px(last): return "dumped"
    if not usable_px(ev_px): return "dumped"     # no evaluation price: cannot score the path; treat as dumped, do not crash
    ev_px = float(ev_px)
    ch = lambda x: (float(x) / ev_px - 1) * 100
    if ch(last) <= CFG["dump"] or (usable_px(lo) and ch(lo) <= CFG["dump"]): return "dumped"
    if usable_px(hi) and ch(hi) >= CFG["up2x"]: return "up2x"
    return "flat"

def main():
    if LIVE:
        print("LIVE=true requested, but live trading is a disabled stub. Refusing to run."); live_swap(); return 1
    s = jload(STATE, None) or dict(cash=CFG["start_usd"], positions={}, day=str(now().date()), day_start_equity=CFG["start_usd"], day_pnl=0.0, halted=False,
                                  halt_reason="", realized_total=0.0, start_equity=CFG["start_usd"], equity=CFG["start_usd"], cooldowns={}, last_pass_ts=0,
                                  mode="paper", loss_streak=0, pause_until=0, last_loss_ids=[])
    for k, v in dict(loss_streak=0, pause_until=0).items(): s.setdefault(k, v)
    watch = jload(WATCH, {}); mem = jload(MEMORY, [])
    if not isinstance(watch, dict): watch = {}
    if not isinstance(mem, list): mem = []
    stats = s.setdefault("stats", {})     # stats[decision][category] counts of resolved coins
    if "--reset-halt" in sys.argv: s["halted"] = False; s["halt_reason"] = ""
    solp = sol_price(); fee = net_fee_usd(solp); notes = []; kills = {}; new_seen = 0
    t_start = time.time()

    def equity_now(): return s["cash"] + sum(p.get("mark", p["cost_usd"]) for p in s["positions"].values())
    def add_memory(rec):
        if any(r["id"] == rec["id"] for r in mem): return
        mem.append(rec); del mem[:-CFG["mem_cap"]]

    while True:
        t_unix = time.time(); today = str(now().date())
        # SCOUT ------------------------------------------------------------
        try:
            for t in http(JUP_T + "recent"):
                if t.get("launchpad") != "pump.fun" or t["id"] in watch or t["id"] in s["positions"]: continue
                c = unix((t.get("firstPool") or {}).get("createdAt") or t.get("createdAt") or "")
                if c and t_unix - c < 120: watch[t["id"]] = dict(sym=t["symbol"], c=c, dev=t.get("dev")); new_seen += 1
        except Exception as e: notes.append(f"scout failed {type(e).__name__}")
        if len(watch) > CFG["watch_cap"]:       # drop the oldest never-evaluated ones first
            for k in sorted((k for k, v in watch.items() if isinstance(v, dict) and "ev" not in v and v.get("c") is not None), key=lambda k: watch[k]["c"])[: len(watch) - CFG["watch_cap"]]: del watch[k]
        # refresh stats for everything old enough to matter + open positions (one batched call per 50 ids) -------------
        ids = [k for k, v in watch.items() if isinstance(v, dict) and v.get("c") is not None and t_unix - v["c"] >= CFG["eval_min_s"] - 60] + [m for m in s["positions"] if m not in watch]
        data = {}
        for i in range(0, len(ids), 50):
            try:
                for t in http(JUP_T + "search?query=" + ",".join(ids[i:i + 50]), timeout=20): data[t["id"]] = t
            except Exception as e: notes.append(f"refresh failed {type(e).__name__}")
        # RISK: manage open positions at the live sell quote ------------------
        for mint, p in list(s["positions"].items()):
            try: out, _ = quote(mint, USDC, int(p["qty_raw"])); val = out / 1e6 - fee; p["last_ok_ts"] = t_unix
            except Exception:
                if t_unix - p.get("last_ok_ts", p["entry_ts"]) > 20 * 60 and p.get("mark", 0) > 0: val = p["mark"] * 0.5     # no exit quote for 20 min = rug-like, haircut
                else: continue
            p["mark"] = val; p["peak"] = max(p.get("peak", val), val)
            ret = val / p["cost_usd"] - 1; peak_ret = p["peak"] / p["cost_usd"] - 1; reason = None
            if ret <= -CFG["stop"]: reason = f"hard stop {ret*100:+.1f}%"
            elif peak_ret >= CFG["trail_on"] and val <= p["peak"] * (1 - CFG["trail"]): reason = f"trailing stop (peak {peak_ret*100:+.1f}%, now {ret*100:+.1f}%)"
            elif t_unix - p["entry_ts"] >= CFG["max_hold_s"]: reason = "max hold"
            elif os.path.exists(KILL): reason = "KILL file flatten"
            if reason:
                pnl = val - p["cost_usd"]; s["cash"] += val; s["realized_total"] += pnl
                trade_log(iso(), "SELL", p["sym"] + "-USDC", f"{p['qty']:.6f}", f"{val / p['qty']:.8f}", f"{fee:.5f}", f"{pnl:.5f}", f"{s['cash']:.4f}", f"{reason} [jupiter]")
                skip_log(p["sym"], mint, "SELL", reason + f" pnl={pnl:+.4f}")
                s["cooldowns"][mint] = t_unix + CFG["cooldown_s"]; del s["positions"][mint]; notes.append(f"SELL {p['sym']} {reason} pnl={pnl:+.4f}")
                if pnl < 0:
                    s["loss_streak"] += 1
                    add_memory(dict(id=f"T-{int(t_unix)}", ts=iso(), src="paper_trade", dev=p.get("dev"), pattern=pattern_of(p.get("f", {})), f=p.get("f", {}),
                                    entry_reason=p.get("why"), res=f"{pnl:+.3f} USD, {reason}", lesson="real paper loss: " + reason))
                    if s["loss_streak"] >= CFG["pause_after"]: s["pause_until"] = t_unix + CFG["pause_s"]; s["loss_streak"] = 0; notes.append("RISK: 3 losses in a row, desk paused 30 min")
                else: s["loss_streak"] = 0
        equity = equity_now()
        if s["day"] != today: s.update(day=today, day_start_equity=equity, day_pnl=0.0, halted=False, halt_reason="")
        s["day_pnl"] = equity - s["day_start_equity"]
        if not s["halted"] and s["day_pnl"] <= -CFG["daily_loss_limit"]:
            s["halted"] = True; s["halt_reason"] = f"daily loss {s['day_pnl']:.2f} <= -{CFG['daily_loss_limit']}"; notes.append("HALT " + s["halt_reason"])
            for mint, p in list(s["positions"].items()):
                val = p.get("mark", p["cost_usd"]); pnl = val - p["cost_usd"]; s["cash"] += val; s["realized_total"] += pnl
                trade_log(iso(), "SELL", p["sym"] + "-USDC", f"{p['qty']:.6f}", f"{val / p['qty']:.8f}", f"{fee:.5f}", f"{pnl:.5f}", f"{s['cash']:.4f}", "daily-loss halt flatten [last mark]")
                del s["positions"][mint]
        # update watch items, resolve outcomes, evaluate ---------------------
        blocked = "KILL file" if os.path.exists(KILL) else ("halted: " + s["halt_reason"] if s["halted"] else ("RISK pause" if s["pause_until"] > t_unix else None))
        bought = 0
        for mint, v in list(watch.items()):
            if not isinstance(v, dict) or v.get("c") is None:
                notes.append(f"drop malformed watch {str(mint)[:8]}"); del watch[mint]; continue
            t = data.get(mint); age = t_unix - v["c"]
            f = facts(t, t_unix) if t else None
            if "ev" in v:                                   # already evaluated: track price path for the outcome
                ev = v["ev"] if isinstance(v.get("ev"), dict) else {}
                if v.get("ev_ts") is None:
                    notes.append(f"drop malformed ev {v.get('sym', str(mint)[:8])}"); del watch[mint]; continue
                px = f["px"] if f else None
                v["miss"] = 0 if usable_px(px) else v.get("miss", 0) + 1
                if usable_px(px):
                    v["lo"] = min(v["lo"], px) if usable_px(v.get("lo")) else px
                    v["hi"] = max(v["hi"], px) if usable_px(v.get("hi")) else px
                    v["last"] = px
                if t_unix - v["ev_ts"] >= CFG["horizon_s"] or v["miss"] >= 3:
                    last = v.get("last") if v["miss"] < 3 else 0
                    ev_px = ev.get("px")
                    cat = outcome_cat(ev_px, v.get("lo"), v.get("hi"), last)
                    d = v.get("dec", "NOEVAL"); stats.setdefault(d, {}); stats[d][cat] = stats[d].get(cat, 0) + 1
                    if cat == "dumped" and (v.get("dec") in ("SKIP", "CLEAR") or v.get("why") in PATTERN_KILLS):
                        chg = ((last or 0) / ev_px - 1) * 100 if usable_px(ev_px) else -100.0
                        add_memory(dict(id=f"V-{mint[:6]}", ts=iso(), src="virtual_loss", dev=v.get("dev"), pattern=pattern_of(ev), f=ev, entry_reason=f"decision was {d}: {v.get('why','')}"[:120],
                                        res=f"dumped {chg:+.0f}% within {CFG['horizon_s']/60:.0f}m", lesson=f"{pattern_of(ev)}: coin with these facts lost 50%+"))
                    del watch[mint]
                continue
            if age > CFG["eval_max_s"] and "ev" not in v: del watch[mint]; continue
            if not f or age < CFG["eval_min_s"]: continue
            if v.get("dec") == "BOUGHT": continue
            if not usable_px(f.get("px")): continue          # never persist an evaluation with px=None/0; retry until eval_max
            dec, why = decide(f, mem, v, t_unix)
            if dec == "WATCH":
                v.setdefault("watch_ts", t_unix); v["why"] = why
                if not v.get("watch_logged"): v["watch_logged"] = 1; skip_log(v["sym"], mint, "WATCH", why)
                v.setdefault("ev0", f); continue
            v["ev"] = f; v["ev_ts"] = t_unix; v["dec"] = dec; v["why"] = why[:120]; v["lo"] = v["hi"] = v["last"] = f["px"]
            if dec == "KILL": kills[why] = kills.get(why, 0) + 1; continue
            if dec == "SKIP": skip_log(v["sym"], mint, "SKIP", why); continue
            # CLEAR -> EXECUTOR signal check (rising, buyers in control); no signal = coin stays CLEAR but is not bought
            sig = (f["chg5m"] or 0) > 0 and (f["buy_share5m"] or 0) >= CFG["buy_share_min"] and (f["net_buyers5m"] or 0) > 0
            if blocked or not sig or mint in s["positions"] or s["cooldowns"].get(mint, 0) > t_unix or len(s["positions"]) >= CFG["max_positions"] or s["cash"] < CFG["trade_usd"] or bought >= CFG["max_new_per_tick"]:
                skip_log(v["sym"], mint, "CLEAR-NOBUY", f"{why}; " + (blocked or ("no entry signal" if not sig else "limits/cooldown"))); continue
            try:
                out, impact = quote(USDC, mint, CFG["trade_usd"] * 1e6); back, _ = quote(mint, USDC, out)
            except Exception as e: skip_log(v["sym"], mint, "CLEAR-NOBUY", f"quote failed {type(e).__name__}"); continue
            cost = (CFG["trade_usd"] - back / 1e6) + 2 * fee; cost_pct = cost / CFG["trade_usd"]
            if cost_pct > CFG["max_cost"] or impact > CFG["max_impact"]: skip_log(v["sym"], mint, "CLEAR-NOBUY", f"cost {cost_pct*100:.2f}% impact {impact*100:.2f}% too high"); continue
            dec_ = int((t or {}).get("decimals") or 6); qty = out / 10 ** dec_; val0 = back / 1e6 - fee
            s["cash"] -= CFG["trade_usd"]; bought += 1; v["dec"] = "BOUGHT"
            why_buy = f"desk: clear [{why}] 5m={f['chg5m']:+.1f}% buy={f['buy_share5m']*100:.0f}% age={f['age_min']}m mcap={f['mcap']:.0f} holders={f['holders']} rt_cost={cost_pct*100:.2f}%"
            s["positions"][mint] = dict(sym=v["sym"], qty=qty, qty_raw=out, entry_px=CFG["trade_usd"] / qty, cost_usd=CFG["trade_usd"], entry_ts=t_unix, mark=val0, peak=val0,
                                        last_ok_ts=t_unix, dev=v.get("dev"), f=f, why=why_buy[:150])
            trade_log(iso(), "BUY", v["sym"] + "-USDC", f"{qty:.6f}", f"{CFG['trade_usd'] / qty:.8f}", f"{fee:.5f}", "", f"{s['cash']:.4f}", why_buy + " [jupiter]")
            skip_log(v["sym"], mint, "BUY", why_buy); notes.append("BUY " + v["sym"])
        if time.time() - t_start + TICK_S >= PASS_S: break
        time.sleep(TICK_S)

    equity = equity_now(); s["equity"] = round(equity, 6); s["day_pnl"] = equity - s["day_start_equity"]; s["last_pass_ts"] = time.time(); s["mode"] = "paper"
    s["cooldowns"] = {k: v for k, v in s["cooldowns"].items() if v > time.time()}
    csv_append(EQUITY, ["time_sast", "equity", "cash", "open", "sol_price"], [iso(), f"{equity:.5f}", f"{s['cash']:.5f}", len(s["positions"]), f"{solp:.3f}"])
    if kills: csv_append(KILLS, ["time_sast", "kills_json"], [iso(), json.dumps(kills, sort_keys=True)])
    jsave(WATCH, watch, separators=(",", ":")); jsave(MEMORY, mem, separators=(",", ":")); jsave(STATE, s, indent=1)
    if os.path.exists(SKIPS):
        rows = open(SKIPS).read().splitlines()
        if len(rows) > CFG["skips_keep"] + 1: open(SKIPS, "w").write("\n".join([rows[0]] + rows[-CFG["skips_keep"]:]) + "\n")
    write_honesty(stats, mem, watch, s)
    print(f"[{iso()}] PAPER pass equity=${equity:.4f} cash=${s['cash']:.4f} open={len(s['positions'])} day_pnl={s['day_pnl']:+.4f} memory={len(mem)} watch={len(watch)} new_launches={new_seen} kills={kills}")
    for n in notes: print("  " + n)
    return 0

def write_honesty(stats, mem, watch, s):
    L = ["# Desk honesty check (paper)", "", f"Rebuilt {iso()} SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).",
         "A block (SKIP) is only worth something if the coin really went bad.", "", "| Desk decision | dumped | flat | up2x | total | % up2x |", "|---|---|---|---|---|---|"]
    for d in ("KILL", "SKIP", "CLEAR", "BOUGHT"):
        c = stats.get(d, {}); tot = sum(c.values())
        L.append(f"| {d} | {c.get('dumped',0)} | {c.get('flat',0)} | {c.get('up2x',0)} | {tot} | {(c.get('up2x',0)/tot*100 if tot else 0):.0f}% |")
    sk = stats.get("SKIP", {}); n = sum(sk.values())
    if n >= 10 and sk.get("up2x", 0) / n > 0.2: L += ["", f"**More than 1 in 5 MEMORY skips went up 2x+ ({sk.get('up2x',0)}/{n}). The gate is too loose or too tight: say it plainly, do not explain it away.**"]
    pats = {}
    for r in mem: pats[r["pattern"]] = pats.get(r["pattern"], 0) + 1
    L += ["", f"Memory: {len(mem)} loss records (virtual losses from watched coins + real paper losses). Per pattern: " + ", ".join(f"{k} {v}" for k, v in sorted(pats.items(), key=lambda x: -x[1])),
          f"Open watch list: {len(watch)} coins. Memory needs {CFG['mem_min']} records before the desk may buy anything.",
          "", "Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins')."]
    open(HONESTY, "w").write("\n".join(L) + "\n")

if __name__ == "__main__": sys.exit(main())
