"""Cloudflare R2 (S3-compatible)."""
import json
import os
import tempfile

_BUCKET = os.environ.get("R2_BUCKET", "")
_PREFIX = os.environ.get("R2_PREFIX", "videos/")
_PUBLIC = os.environ.get("R2_PUBLIC_URL", "").rstrip("/")
_EXT = (".mp4", ".mov", ".m4v")
_c = None


def _client():
    global _c
    if _c is None:
        import boto3
        _c = boto3.client(
            "s3",
            endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
        )
    return _c


def list_videos():
    """Naam ke order mein: 001_a.mp4, 002_b.mp4 ... isi order mein post honge."""
    out = []
    pages = _client().get_paginator("list_objects_v2").paginate(Bucket=_BUCKET, Prefix=_PREFIX)
    for page in pages:
        for o in page.get("Contents", []):
            if o["Key"].lower().endswith(_EXT):
                out.append({"key": o["Key"], "etag": o["ETag"].strip('"'), "size": o["Size"]})
    return sorted(out, key=lambda v: v["key"])


def read_json(video_key):
    """Optional per-video override: 001_tips.mp4 ke saath 001_tips.json."""
    key = video_key.rsplit(".", 1)[0] + ".json"
    try:
        body = _client().get_object(Bucket=_BUCKET, Key=key)["Body"].read()
        data = json.loads(body)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        code = getattr(e, "response", {}).get("Error", {}).get("Code")
        if code not in ("NoSuchKey", "404"):
            print(f"  WARN: {key} padh nahi paya: {type(e).__name__}")
        return {}


def download(key):
    path = os.path.join(tempfile.gettempdir(), os.path.basename(key))
    _client().download_file(_BUCKET, key, path)
    return path


def public_url(key):
    return f"{_PUBLIC}/{key}"
