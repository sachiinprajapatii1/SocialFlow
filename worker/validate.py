"""Upload se pehle video check (ffprobe GitHub runner par pehle se hai)."""
import json
import shutil
import subprocess


def probe(src):
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                        "-show_format", "-of", "json", src],
                       capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise RuntimeError("ffprobe: " + r.stderr[-200:])
    return json.loads(r.stdout)


def evaluate(info, max_seconds, min_seconds=3):
    streams = info.get("streams") or []
    if not streams:
        return False, "video stream nahi mila"
    s = streams[0]
    w, h = int(s.get("width") or 0), int(s.get("height") or 0)
    rot = (s.get("tags") or {}).get("rotate")
    for sd in s.get("side_data_list") or []:
        if "rotation" in sd:
            rot = sd["rotation"]
    try:
        if abs(int(float(rot))) % 180 == 90:
            w, h = h, w
    except (TypeError, ValueError):
        pass
    dur = float((info.get("format") or {}).get("duration") or 0)
    if dur < min_seconds:
        return False, f"bahut chhoti video ({dur:.1f}s)"
    if dur > max_seconds:
        return False, f"bahut lambi video ({dur:.0f}s, limit {max_seconds}s)"
    if w > h:
        return False, f"vertical nahi hai ({w}x{h}); 9:16 chahiye"
    return True, ""


def check(src, max_seconds):
    try:
        info = probe(src)
    except Exception as e:
        print("  validation skip:", e)
        return True, ""
    if info is None:
        print("  ffprobe nahi mila, validation skip")
        return True, ""
    return evaluate(info, max_seconds)
