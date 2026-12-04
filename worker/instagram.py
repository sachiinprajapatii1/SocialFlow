"""Instagram Reels via Meta Graph API (container -> poll -> publish).
Token header mein jata hai (URL mein nahi), taaki logs mein leak na ho."""
import os
import time

import requests


def _base():
    return f"https://graph.facebook.com/{os.environ.get('IG_API_VERSION') or 'v23.0'}"


def _check(r):
    if not r.ok:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:400]}")
    return r.json()


def publish(video_url, caption):
    uid = os.environ["IG_USER_ID"]
    hdr = {"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"}
    base = _base()
    share = (os.environ.get("IG_SHARE_TO_FEED") or "true").lower()
    c = _check(requests.post(f"{base}/{uid}/media", headers=hdr, timeout=60, data={
        "media_type": "REELS", "video_url": video_url, "caption": caption[:2200],
        "share_to_feed": share}))["id"]
    for _ in range(60):  # max ~10 min
        s = _check(requests.get(f"{base}/{c}", headers=hdr, timeout=30,
                                params={"fields": "status_code"}))
        if s["status_code"] == "FINISHED":
            break
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {s}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram processing timeout")
    media_id = _check(requests.post(f"{base}/{uid}/media_publish", headers=hdr, timeout=60,
                                    data={"creation_id": c}))["id"]
    try:  # publish ho chuka; link na mile to bhi failure mat maano (duplicate se bachao)
        info = _check(requests.get(f"{base}/{media_id}", headers=hdr, timeout=30,
                                   params={"fields": "permalink"}))
        return info.get("permalink", media_id)
    except Exception:
        return f"instagram:{media_id}"
