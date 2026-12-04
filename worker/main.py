"""Entry point: python -m worker.main  (GitHub Actions har 10 min chalata hai)."""
import os
import re
import sys
from datetime import datetime, timedelta

from . import config, db, storage, validate
from .util import as_list, notify, parse_hhmm, pick_hashtags, redact, render, trim_tags

LOG = []


class InvalidVideo(Exception):
    pass


def log(msg):
    print(msg, flush=True)
    LOG.append(str(msg))


# ---------- time ----------
def due_slots(times, now):
    out = []
    for t in times:
        h, m = parse_hhmm(t)
        start = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if start <= now < start + timedelta(minutes=config.SLOT_WINDOW_MIN):
            out.append(f"{start:%Y-%m-%d %H:%M}")
    return out


def next_slots(times, now, hours=24):
    out = []
    for d in (0, 1):
        day = now + timedelta(days=d)
        for t in times:
            h, m = parse_hhmm(t)
            dt = day.replace(hour=h, minute=m, second=0, microsecond=0)
            if now <= dt <= now + timedelta(hours=hours):
                out.append(dt)
    return sorted(out)


# ---------- text ----------
def derive_name(key):
    name = os.path.splitext(os.path.basename(key))[0]
    cleaned = re.sub(r"^\d+[_\-\s]+", "", name)
    cleaned = re.sub(r"[_\-]+", " ", cleaned).strip()
    return cleaned or name


def build_text(platform, video, now, side):
    base = config.YT if platform == "youtube" else config.IG
    cfg = dict(base)
    for k, v in (side.get(platform) or {}).items():      # per-video JSON override
        if v in (None, "", []):
            continue
        cfg[k] = as_list(v) if k in ("keywords", "hashtags") else v
    name = side.get("name") or derive_name(video["key"])
    if config.TITLE_CASE:
        name = name.title()
    ctx = {"name": name, "date": f"{now:%d %b %Y}", "keywords": ", ".join(cfg["keywords"]),
           "hashtags": pick_hashtags(cfg["hashtags"], cfg["hashtags_max"], cfg["hashtags_shuffle"])}
    if platform == "youtube":
        title = render(cfg["title"], ctx)[:100] or name
        desc = render(cfg["description"], ctx)
        if config.YT_AUTO_SHORTS_TAG and "#shorts" not in (title + desc).lower():
            desc = (desc + "\n#Shorts").strip()
        return {"title": title, "description": desc[:5000], "tags": trim_tags(cfg["keywords"]),
                "privacy": cfg["privacy"], "category": cfg["category"]}
    return {"title": name, "caption": render(cfg["caption"], ctx)[:2200]}


# ---------- config check ----------
def problems():
    need = ["R2_BUCKET", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"]
    if not config.DRY_RUN:
        need += ["SUPABASE_URL", "SUPABASE_SERVICE_KEY"]
    out = []
    for prefix, cfg, keys in (("YT", config.YT, ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]),
                              ("IG", config.IG, ["IG_USER_ID", "IG_ACCESS_TOKEN", "R2_PUBLIC_URL"])):
        if not cfg["enabled"]:
            continue
        if not config.DRY_RUN:
            need += keys
        if not cfg["times"] and not config.FORCE_NOW:
            out.append(f"{prefix}: POST_TIMES (ya {prefix}_POST_TIMES) set nahi hai")
        for t in cfg["times"]:
            try:
                parse_hhmm(t)
            except Exception:
                out.append(f"{prefix}: time galat hai '{t}' (format HH:MM, jaise 09:30)")
    out += [f"missing: {k}" for k in dict.fromkeys(need) if not config.env(k)]
    if not any(c["enabled"] for c in (config.YT, config.IG)):
        out.append("YouTube aur Instagram dono disabled hain")
    return out


# ---------- posting ----------
def _post_youtube(path, t):
    from . import youtube
    return youtube.upload(path, t["title"], t["description"], t["tags"], t["privacy"], t["category"])


def _post_instagram(url, t):
    from . import instagram
    return instagram.publish(url, t["caption"])


def process(platform, video, slot, now):
    """Return: ok | failed | invalid | quota | skipped"""
    cfg = config.YT if platform == "youtube" else config.IG
    label = "YouTube" if platform == "youtube" else "Instagram"
    t = build_text(platform, video, now, storage.read_json(video["key"]))
    log(f"[{platform}] {video['key']} -> {t['title']!r}")
    if config.DRY_RUN:
        log("  DRY_RUN preview:\n" + (t.get("description") or t["caption"]))
        return "ok"
    uid = db.claim(platform, video["key"], video["etag"], slot)
    if not uid:
        log("  skip: pehle se claimed")
        return "skipped"
    path = None
    try:
        if platform == "youtube":
            path = src = storage.download(video["key"])
        else:
            src = storage.public_url(video["key"])
        if config.VALIDATE:
            ok, reason = validate.check(src, cfg["max_seconds"])
            if not ok:
                raise InvalidVideo(reason)
        link = _post_youtube(path, t) if platform == "youtube" else _post_instagram(src, t)
    except InvalidVideo as e:
        db.finish(uid, "failed", error=f"invalid video: {e}", permanent=True)
        log(f"  INVALID: {e}")
        notify(f"⚠️ {label}: {video['key']} skip (invalid): {e}")
        return "invalid"
    except Exception as e:
        err = redact(e)
        quota = "quotaExceeded" in err
        db.finish(uid, "failed", error=err[:500], refund=quota)
        log(f"  FAILED: {err[:300]}")
        notify(f"❌ {label} fail: {video['key']}\n{err[:300]}")
        return "quota" if quota else "failed"
    finally:
        if path and os.path.exists(path):
            os.remove(path)
    db.finish(uid, "success", link=link)
    log(f"  OK {link}")
    notify(f"✅ {label}: {t['title']}\n{link}")
    return "ok"


def run(now=None):
    now = now or datetime.now(config.TZ)
    log(f"Run @ {now:%Y-%m-%d %H:%M %Z} | dry={config.DRY_RUN} force={config.FORCE_NOW}")
    errs = problems()
    if errs:
        for e in errs:
            log("CONFIG ERROR: " + e)
        notify("⚙️ SocialFlow config error:\n" + "\n".join(errs))
        return 1
    if not config.DRY_RUN:
        db.reset_stale()
    videos, failed_any = None, False
    for platform, cfg in (("youtube", config.YT), ("instagram", config.IG)):
        if not cfg["enabled"]:
            continue
        slots = [f"{now:%Y-%m-%d %H:%M}*"] if config.FORCE_NOW else due_slots(cfg["times"], now)
        if not slots:
            nxt = next_slots(cfg["times"], now)[:3]
            log(f"[{platform}] abhi slot nahi. Agle: " + (", ".join(f"{d:%H:%M}" for d in nxt) or "aaj koi nahi"))
        for slot in slots:
            need = cfg["per_slot"] - (0 if config.DRY_RUN else db.count_slot(platform, slot))
            if need <= 0:
                log(f"[{platform}] slot {slot} pehle hi poora")
                continue
            videos = videos if videos is not None else storage.list_videos()
            keys, hashes = (set(), set()) if config.DRY_RUN else db.blocked(platform)
            todo, seen = [], set(hashes)
            for v in videos:                      # key + file-hash dono se duplicate rokte hain
                if v["key"] in keys or v["etag"] in seen:
                    continue
                seen.add(v["etag"])
                todo.append(v)
            if not todo:
                log(f"[{platform}] koi nayi video nahi - R2 mein upload karo!")
                notify(f"⚠️ {platform}: video khatam. R2 mein nayi videos daalo.")
                continue
            done = fails = 0
            for v in todo:
                if done >= need or fails >= config.MAX_FAILS_PER_RUN:
                    break
                res = process(platform, v, slot, now)
                if res == "ok":
                    done += 1
                elif res == "quota":
                    log(f"[{platform}] quota khatam, kal try hoga")
                    break
                elif res == "failed":
                    fails += 1
                    failed_any = True
            left = len(todo) - done
            if done and left <= config.LOW_STOCK:
                notify(f"⚠️ {platform}: sirf {left} video bachi hain. Nayi upload karo.")
    return 2 if failed_any else 0


def write_summary():
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("### SocialFlow run\n```\n" + "\n".join(LOG) + "\n```\n")


if __name__ == "__main__":
    code = 1
    try:
        code = run()
    finally:
        write_summary()
    sys.exit(code)
