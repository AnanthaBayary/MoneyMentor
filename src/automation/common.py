"""Shared helpers for the automation layer (paths, config, IST time, status file)."""
import json
import os
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
IST = timezone(timedelta(hours=5, minutes=30))
STATUS = os.path.join(ROOT, "results", "pipeline_status.json")
HEARTBEAT = os.path.join(ROOT, "results", "scheduler_heartbeat.json")
RETRY_STATE = os.path.join(ROOT, "results", "scheduler_retry_state.json")
LOGS = os.path.join(ROOT, "logs")
DEFAULT_CFG = {"run_time_ist": "18:30", "weekdays_only": True, "retrain_every_days": 30, "scheduler_max_attempts": 3,
               "ban_list": {"enabled": True}, "news": {"enabled": True, "start": "2019-01-01", "test_start": 2022},
               "step_timeout_minutes": {"prices": 40, "ban_list": 60, "news_fetch": 240, "news_features": 60,
                                        "retrain": 120, "connectedness": 20, "asof": 30, "data_quality": 10,
                                        "check": 10}}


def now_ist():
    return datetime.now(IST)


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    p = os.path.join(ROOT, "config", "automation.json")
    if os.path.exists(p):
        user = json.load(open(p))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def read_json(path, default=None):
    try:
        return json.load(open(path))
    except Exception:
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(obj, open(tmp, "w"), indent=2, default=str)
    os.replace(tmp, path)


def last_run_date():
    """Return the latest fully successful job date; failed/warning runs remain due for retry."""
    st = read_json(STATUS, {}) or {}
    successful = st.get("last_successful_run") or {}
    if successful.get("date"):
        return successful["date"]
    # Backward compatibility: only trust legacy last_run records explicitly marked ok.
    lr = st.get("last_run") or {}
    return lr.get("date") if lr.get("finished") and lr.get("status") == "ok" and lr.get("mode") != "targeted" else None
