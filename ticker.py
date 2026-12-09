#!/usr/bin/env python3
"""Self-ticking dispatcher for the paper bots (free; public repo). One GitHub Actions job = one ticker link in the chain.
Every LOOP_S seconds it checks each bot's run list: if the newest run of that bot is older than its interval
(minus slack) and no run of it is queued/in progress, it dispatches the bot (workflow_dispatch, retried once).
Near the end of the job it dispatches the NEXT ticker run, which waits in the ticker concurrency group until this
job ends, so only one chain exists and the handoff does not depend on this job finishing cleanly. A backup cron on
ticker.yml also starts a link if the chain died and none is queued.
Writes ticker_status.json (heartbeat) which leaderboard.py shows. Uses GITHUB_TOKEN from the environment; never prints it."""
import json, os, subprocess, sys, time, urllib.request, urllib.error, datetime as dt

REPO = os.environ.get("GITHUB_REPOSITORY", "PixelsDojo/paper-trading-bots")
API = "https://api.github.com"
TZ = dt.timezone(dt.timedelta(hours=2))
BOTS = {"hare": 5 * 60, "pumpdesk": 10 * 60, "phantom": 15 * 60, "degen": 15 * 60, "tortoise": 30 * 60}   # intended intervals (seconds)
LOOP_S = 30
JOB_S = float(os.environ.get("TICKER_JOB_MIN", "330")) * 60     # ~5.5 h, well under the 6 h job limit
HANDOFF_BEFORE_S = 10 * 60
SLACK_S = 45                                                      # start a bot a little early so the tick grid doesn't drift
STATUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ticker_status.json")
BUSY = {"queued", "in_progress", "waiting", "requested", "pending"}
TEST = os.environ.get("TICKER_DRY") == "1"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "paper-trading-bots-ticker"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read(); return json.loads(raw) if raw else {}

def runs(wf):
    return api("GET", f"/repos/{REPO}/actions/workflows/{wf}.yml/runs?per_page=10").get("workflow_runs", [])

def ts(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

def dispatch(wf, dry=False):
    for attempt in (1, 2):
        try:
            if not dry: api("POST", f"/repos/{REPO}/actions/workflows/{wf}.yml/dispatches", {"ref": "main"})
            return True
        except urllib.error.HTTPError as e:
            print(f"  dispatch {wf} attempt {attempt} failed: HTTP {e.code}")
        except Exception as e:
            print(f"  dispatch {wf} attempt {attempt} failed: {type(e).__name__}")
        time.sleep(10)
    return False

def load_status():
    try: return json.load(open(STATUS))
    except Exception: return {}

def save_status(st):
    json.dump(st, open(STATUS + ".tmp", "w"), indent=1); os.replace(STATUS + ".tmp", STATUS)

def commit_status():
    """push ticker_status.json so the leaderboard can show the heartbeat (best effort, never fails the ticker)"""
    g = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True)
    try:
        g("config", "user.name", "paper-bot"); g("config", "user.email", "paper-bot@users.noreply.github.com")
        g("add", "ticker_status.json")
        if g("diff", "--cached", "--quiet").returncode == 0: return True
        g("commit", "-m", "ticker heartbeat")
        for _ in range(3):
            g("pull", "--rebase", "origin", "main")
            if g("push", "origin", "HEAD:main").returncode == 0: return True
            time.sleep(5)
    except Exception: pass
    return False

def fmt(t): return dt.datetime.fromtimestamp(t, TZ).isoformat(timespec="seconds")

def queue_next(dry, when):
    """dispatch the next ticker link unless another one is already queued (the running one is in_progress, so it isn't counted)"""
    try:
        tr = runs("ticker"); queued = [r for r in tr if r["status"] in BUSY and r["status"] != "in_progress"]
    except Exception: queued = []
    if queued: print(f"  handoff {when}: another ticker link already queued"); return True
    ok = dispatch("ticker", dry); print(f"  handoff {when}: next ticker queued={ok}"); return ok

def main():
    start = time.time(); st = load_status()
    me = str(os.environ.get("GITHUB_RUN_ID", ""))
    if st.get("chain_started_sast") and st.get("prev_run_id") not in (None, me) and st.get("job_elapsed_min", 0) < 5:
        print(f"rapid restart detected (previous link ran {st.get('job_elapsed_min')} min). Sleeping 10 min to avoid a loop."); time.sleep(600)
    st["prev_run_id"] = me
    st["chain_started_sast"] = st.get("chain_started_sast") or fmt(start)
    st["ticker_run_id"] = os.environ.get("GITHUB_RUN_ID", "")
    dry = TEST; last_commit = start; handed = queue_next(dry, "at start")
    print(f"ticker start {fmt(start)} job={JOB_S/60:.0f}min dry={dry}")
    while True:
        now = time.time(); report = []
        for bot, iv in BOTS.items():
            try: rl = runs(bot)
            except Exception as e:
                report.append(f"{bot}: list failed {type(e).__name__}"); continue
            busy = [r for r in rl if r["status"] in BUSY]
            newest = max((ts(r["created_at"]) for r in rl), default=0)
            age = now - newest
            if busy: report.append(f"{bot}: busy({len(busy)})")
            elif age >= iv - SLACK_S:
                ok = dispatch(bot, dry); report.append(f"{bot}: dispatched={ok} (last run {age/60:.1f} min ago)")
                if ok: st.setdefault("last_dispatch_sast", {})[bot] = fmt(now)
            else: report.append(f"{bot}: wait ({age/60:.1f}/{iv/60:.0f} min)")
        # handoff near the end too (covers a queued link that got cancelled in the meantime)
        elapsed = now - start
        if not handed and elapsed >= JOB_S - HANDOFF_BEFORE_S: handed = queue_next(dry, "near end")
        st["heartbeat_sast"] = fmt(now); st["job_elapsed_min"] = round(elapsed / 60, 1); st["handoff_queued"] = handed
        save_status(st)
        if os.environ.get("GITHUB_ACTIONS") and now - last_commit >= 15 * 60:
            commit_status(); last_commit = now
        print(f"[{fmt(now)}] " + " | ".join(report), flush=True)
        if elapsed + LOOP_S >= JOB_S: break
        time.sleep(LOOP_S)
    if not handed: queue_next(dry, "at end")   # last-chance handoff
    print("ticker job end", fmt(time.time()))
if __name__ == "__main__": main()
