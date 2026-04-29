#!/usr/bin/env python3
"""
Multi-Agent Dashboard Health Monitor
Periodically probes API + page health, logs to logs/monitor_*.log, alerts on failure.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "http://localhost:18787"
LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
CHECK_INTERVAL = 15  # seconds
ALERT_AFTER = 3       # consecutive failures before alert

history: list[dict] = []
consecutive_fails = 0

def now():
    return datetime.now(timezone.utc)

def log(level, msg):
    ts = now().strftime("%H:%M:%S")
    print(f"[{ts}] {level:5s} {msg}", flush=True)

def probe(path, timeout=5):
    t0 = time.time()
    try:
        with urllib.request.urlopen(f"{BASE}{path}", timeout=timeout) as r:
            elapsed = (time.time() - t0) * 1000
            return {"path": path, "status": r.status, "elapsed_ms": round(elapsed, 1), "ok": r.status == 200}
    except Exception as e:
        elapsed = (time.time() - t0) * 1000
        return {"path": path, "status": 0, "elapsed_ms": round(elapsed, 1), "ok": False, "error": str(e)}

def write_log():
    date_str = now().strftime("%Y%m%d")
    logfile = LOG_DIR / f"monitor_{date_str}.log"
    with open(logfile, "a") as f:
        for entry in history[-6:]:
            f.write(json.dumps(entry) + "\n")

def alert(issue):
    banner = f"⚠️  ALERT: {issue}"
    print(f"\n{'='*60}\n{banner}\n{'='*60}\n", flush=True)

def main():
    global consecutive_fails
    print(f"🩺 Dashboard Monitor started — probing {BASE} every {CHECK_INTERVAL}s")
    print(f"   Logs: {LOG_DIR}\n")

    while True:
        results = [
            probe("/api/agents", timeout=15),
            probe("/api/ccb/status"),
            probe("/api/tokens"),
            probe("/api/events"),
        ]

        all_ok = all(r["ok"] for r in results)
        avg_ms = sum(r["elapsed_ms"] for r in results) / len(results)

        if all_ok:
            consecutive_fails = 0
            log("OK", f"avg {avg_ms:.0f}ms — 4/4 endpoints healthy")
        else:
            consecutive_fails += 1
            failed = [r["path"] for r in results if not r["ok"]]
            log("FAIL", f"{len(failed)} endpoints down: {failed}  ({consecutive_fails}/{ALERT_AFTER})")
            if consecutive_fails >= ALERT_AFTER:
                alert(f"{consecutive_fails} consecutive failures — endpoints: {failed}")

        entry = {
            "timestamp": now().isoformat(),
            "all_ok": all_ok,
            "avg_ms": round(avg_ms, 1),
            "consecutive_fails": consecutive_fails,
            "results": results,
        }
        history.append(entry)
        if len(history) > 1000:
            history.pop(0)

        write_log()
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nMonitor stopped.")
        sys.exit(0)
