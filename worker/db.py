"""Supabase REST (extra library nahi chahiye)."""
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

from . import config

_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
_URL = os.environ.get("SUPABASE_URL", "").rstrip("/") + "/rest/v1/uploads"
_H = {"apikey": _KEY, "Authorization": f"Bearer {_KEY}", "Content-Type": "application/json"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _get(params):
    r = requests.get(_URL, headers=_H, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _patch(params, body):
    body["updated_at"] = _now()
    r = requests.patch(_URL, headers={**_H, "Prefer": "return=representation"},
                       params=params, json=body, timeout=30)
    r.raise_for_status()
    return r.json()


def reset_stale():
    """Crash hui 'processing' rows ko 1 ghante baad failed mark karo."""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    _patch({"status": "eq.processing", "updated_at": f"lt.{cutoff}"},
           {"status": "failed", "error": "stale: worker crashed"})


def blocked(platform):
    """Keys/hashes jinhe dobara upload nahi karna."""
    rows = _get({
        "platform": f"eq.{platform}",
        "select": "video_key,file_hash",
        "or": f"(status.in.(success,processing),and(status.eq.failed,attempts.gte.{config.MAX_RETRIES}))",
    })
    return {r["video_key"] for r in rows}, {r["file_hash"] for r in rows if r["file_hash"]}


def count_slot(platform, slot):
    rows = _get({"platform": f"eq.{platform}", "slot": f"eq.{slot}",
                 "status": "in.(success,processing)", "select": "id"})
    return len(rows)


def claim(platform, key, etag, slot):
    """Row banao (ya failed row retry karo). None = koi aur kar chuka hai."""
    r = requests.post(_URL, headers={**_H, "Prefer": "return=representation"}, timeout=30,
                      json={"platform": platform, "video_key": key, "file_hash": etag, "slot": slot})
    if r.status_code == 201:
        return r.json()[0]["id"]
    if r.status_code == 409:
        rows = _get({"platform": f"eq.{platform}", "video_key": f"eq.{key}", "select": "id,status,attempts"})
        if rows and rows[0]["status"] == "failed" and rows[0]["attempts"] < config.MAX_RETRIES:
            _patch({"id": f"eq.{rows[0]['id']}", "status": "eq.failed"},
                   {"status": "processing", "attempts": rows[0]["attempts"] + 1,
                    "slot": slot, "error": None})
            return rows[0]["id"]
        return None
    r.raise_for_status()


def finish(uid, status, link=None, error=None, permanent=False, refund=False):
    """permanent=True: dobara try nahi hoga. refund=True: attempt wapas (quota jaise errors)."""
    body = {"status": status, "link": link, "error": error}
    if permanent:
        body["attempts"] = config.MAX_RETRIES
    elif refund:
        row = _get({"id": f"eq.{uid}", "select": "attempts"})
        body["attempts"] = max((row[0]["attempts"] if row else 1) - 1, 0)
    for i in range(3):  # DB hiccup par 3 baar try
        try:
            return _patch({"id": f"eq.{uid}"}, body)
        except Exception:
            if i == 2:
                raise
            time.sleep(2 * (i + 1))


def recent(limit=500):
    return _get({"select": "platform,video_key,status,attempts,link,error,slot,updated_at",
                 "order": "updated_at.desc", "limit": str(limit)})


def counts():
    return Counter((r["platform"], r["status"]) for r in recent(5000))
