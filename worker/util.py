import os
import random
import re

import requests

from . import config

_SECRETS = ["SUPABASE_SERVICE_KEY", "R2_SECRET_ACCESS_KEY", "R2_ACCESS_KEY_ID", "YT_CLIENT_SECRET",
            "YT_REFRESH_TOKEN", "IG_ACCESS_TOKEN", "TELEGRAM_BOT_TOKEN"]


def redact(s):
    """Logs/errors/Telegram mein secrets kabhi na jayein."""
    s = str(s)
    for k in _SECRETS:
        v = os.getenv(k)
        if v and len(v) > 6:
            s = s.replace(v, "***")
    return re.sub(r"(access_token=)[^&\s]+", r"\1***", s)


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def render(tpl, ctx):
    try:
        return tpl.format_map(_Safe(ctx))
    except Exception:
        return tpl


def as_list(v):
    if isinstance(v, str):
        v = v.split(",")
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def _norm_tag(t):
    t = str(t).strip().replace(" ", "")
    return t if (not t or t.startswith("#")) else "#" + t


def pick_hashtags(items, max_n=0, shuffle=False):
    seen, out = set(), []
    for t in map(_norm_tag, items):
        if len(t) > 1 and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    if shuffle:
        random.shuffle(out)
    if max_n and len(out) > max_n:
        out = out[:max_n]
    return " ".join(out)


def trim_tags(tags, limit=450):
    """YouTube tags total ~500 chars tak hi allowed."""
    out, total = [], 0
    for t in tags:
        cost = len(t) + (2 if " " in t else 0) + 1
        if total + cost > limit:
            break
        out.append(t)
        total += cost
    return out


def parse_hhmm(t):
    h, m = t.strip().split(":")
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError(f"galat time: {t}")
    return h, m


def notify(msg):
    """Optional Telegram alert (free). TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID."""
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not tok or not chat or config.DRY_RUN:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      json={"chat_id": chat, "text": redact(msg)[:3500]}, timeout=15)
    except Exception:
        pass
