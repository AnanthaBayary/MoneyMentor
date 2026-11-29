"""
ONE command to run everything:      python start.py

  * starts the scheduler (automatic daily data refresh, news, forecasts, early warnings, periodic retraining)
  * starts the dashboard at http://localhost:8501

The scheduler runs a catch-up job right away if the last completed job is older than the last scheduled run, so
the first start after unzipping refreshes the stale data automatically. Press Ctrl+C to stop both.
Options:  python start.py --no-scheduler     (dashboard only)      python start.py --port 8600      python start.py --headless  (on a server)
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-scheduler", action="store_true")
    ap.add_argument("--port", default="8501")
    ap.add_argument("--headless", action="store_true", help="server mode: do not try to open a browser")
    a = ap.parse_args()
    procs = []
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    if not a.no_scheduler:
        log = open(os.path.join(ROOT, "logs", "scheduler.log"), "a", buffering=1)
        procs.append(subprocess.Popen([sys.executable, os.path.join("src", "automation", "scheduler.py")], cwd=ROOT,
                                      stdout=log, stderr=subprocess.STDOUT))
        print("Scheduler started (log: logs/scheduler.log).")
    procs.append(subprocess.Popen([sys.executable, "-m", "streamlit", "run", os.path.join("app", "dashboard.py"),
                                   "--server.port", a.port, "--server.headless", "true" if a.headless else "false"], cwd=ROOT))
    print(f"Dashboard: http://localhost:{a.port}   (Ctrl+C to stop everything)")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        print("Stopped.")
