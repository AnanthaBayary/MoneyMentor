"""Bounded dashboard smoke check using the project's Streamlit stub.

This catches missing generated files and dashboard execution errors without
starting a long-running Streamlit server.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    required = [
        os.path.join(ROOT, "results", "current_forecasts.csv"),
        os.path.join(ROOT, "results", "asof_metadata.json"),
        os.path.join(ROOT, "results", "connectedness_stock_total.csv"),
    ]
    missing = [os.path.relpath(p, ROOT) for p in required if not os.path.exists(p)]
    if missing:
        print(json.dumps({"status": "blocked", "missing": missing}, indent=2))
        return 2
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tests", "streamlit_stub_run.py")],
        cwd=ROOT, capture_output=True, text=True,
    )
    report = {
        "status": "ok" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "stdout": result.stdout[-1000:],
        "stderr": result.stderr[-1000:],
    }
    print(json.dumps(report, indent=2))
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
