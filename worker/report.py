"""Status dekho: python -m worker.report   (local .env ke saath)"""
from . import db


def main():
    c = db.counts()
    print("== Summary ==")
    for p in ("youtube", "instagram"):
        print(f"{p:10} success={c[(p, 'success')]} processing={c[(p, 'processing')]} failed={c[(p, 'failed')]}")
    print("\n== Recent failures ==")
    for r in [r for r in db.recent(200) if r["status"] == "failed"][:10]:
        print(f"{r['platform']:10} {r['video_key']} (try {r['attempts']}): {(r['error'] or '')[:120]}")
    print("\n== Last 10 posts ==")
    for r in [r for r in db.recent(200) if r["status"] == "success"][:10]:
        print(f"{r['platform']:10} {r['updated_at'][:16]} {r['link']}")


if __name__ == "__main__":
    main()
