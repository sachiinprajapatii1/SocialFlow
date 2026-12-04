"""Saari settings environment se aati hain. Code kabhi mat badlo.
Local: .env file | GitHub: Variables + Secrets (workflow edit karne ki zarurat nahi)."""
import json
import os
from zoneinfo import ZoneInfo


def _load_dotenv(path=".env"):
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if not os.environ.get(k):
            os.environ[k] = v


def _load_json_env():
    """GitHub Actions: toJSON(vars) / toJSON(secrets) -> naya variable add karo, bas."""
    for name in ("VARS_JSON", "SECRETS_JSON"):
        raw = os.environ.get(name)
        if not raw:
            continue
        try:
            for k, v in json.loads(raw).items():
                if isinstance(v, str) and v != "" and not os.environ.get(k):
                    os.environ[k] = v
        except ValueError:
            print(f"WARN: {name} parse nahi hua")


_load_dotenv()
_load_json_env()


def env(key, default=""):
    v = os.getenv(key)
    return (v if v is not None and v.strip() != "" else default).strip()


def flag(key, default="true"):
    return env(key, default).lower() in ("1", "true", "yes", "on")


def num(key, default):
    try:
        return int(env(key, str(default)))
    except ValueError:
        return int(default)


def csv(key):
    return [x.strip() for x in env(key).split(",") if x.strip()]


def text(key, default=""):
    return env(key, default).replace("\\n", "\n")


TZ = ZoneInfo(env("TIMEZONE", "Asia/Kolkata"))
DRY_RUN = flag("DRY_RUN", "false")
FORCE_NOW = flag("FORCE_NOW", "false")        # slot ignore karke abhi post (testing)
VALIDATE = flag("VALIDATE", "true")           # ffprobe se video check
TITLE_CASE = flag("TITLE_CASE", "false")      # {name} ko Title Case karo
SLOT_WINDOW_MIN = num("SLOT_WINDOW_MIN", 29)
MAX_RETRIES = num("MAX_RETRIES", 3)
MAX_FAILS_PER_RUN = num("MAX_FAILS_PER_RUN", 2)
LOW_STOCK = num("LOW_STOCK", 3)               # itni videos bachne par Telegram alert


def platform(prefix, creds_key, max_tags, max_seconds):
    # creds hon (ya dry-run) to default ON, warna OFF; explicit *_ENABLED sabse upar
    default_on = "true" if (DRY_RUN or env(creds_key)) else "false"
    return {
        "enabled": flag(f"{prefix}_ENABLED", default_on),
        "times": csv(f"{prefix}_POST_TIMES") or csv("POST_TIMES"),
        "per_slot": num(f"{prefix}_VIDEOS_PER_SLOT", num("VIDEOS_PER_SLOT", 1)),
        "keywords": csv(f"{prefix}_KEYWORDS"),
        "hashtags": csv(f"{prefix}_HASHTAGS"),
        "hashtags_max": num(f"{prefix}_HASHTAGS_MAX", max_tags),
        "hashtags_shuffle": flag(f"{prefix}_HASHTAGS_SHUFFLE", "false"),
        "max_seconds": num(f"{prefix}_MAX_SECONDS", max_seconds),
    }


YT = platform("YT", "YT_REFRESH_TOKEN", 15, 180)
YT.update(
    title=text("YT_TITLE", "{name}"),
    description=text("YT_DESCRIPTION", "{name}\n\n{hashtags}"),
    privacy=env("YT_PRIVACY", "public"),
    category=env("YT_CATEGORY_ID", "22"),
)
YT_AUTO_SHORTS_TAG = flag("YT_AUTO_SHORTS_TAG", "true")

IG = platform("IG", "IG_ACCESS_TOKEN", 30, 90)
IG.update(caption=text("IG_CAPTION", "{name}\n\n{hashtags}"))
