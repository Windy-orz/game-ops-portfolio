"""
Steam 评论全量采集 v2 — 每个版本窗口内拉取全部评论
版本窗口: 上线日 → 下一版本上线前一天（无缝、无重叠）
用法: python scripts/fetch_reviews_v2.py
预计耗时: ~30-40分钟
"""
import requests, json, time, os
from datetime import datetime

APP_ID = 3564740
API_URL = f"https://store.steampowered.com/appreviews/{APP_ID}"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "reviews_full")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 新版本窗口: 上线日 → 下版本上线前一天
VERSIONS = [
    {"name": "V1.0_Launch",           "start": "2025-11-16", "end": "2025-12-10"},
    {"name": "V1.1_TimelessBonds",    "start": "2025-12-11", "end": "2026-01-07"},
    {"name": "V1.2_LiveToGame",       "start": "2026-01-08", "end": "2026-02-05"},
    {"name": "V1.3_SpringBliss",      "start": "2026-02-06", "end": "2026-03-05"},
    {"name": "V1.4_HomeAfar",         "start": "2026-03-06", "end": "2026-04-01"},
    {"name": "V1.5_AsSnowFalls",      "start": "2026-04-02", "end": "2026-04-29"},
    {"name": "V1.6_FlowsOfDreams",    "start": "2026-04-30", "end": "2026-05-27"},
    {"name": "V1.7_ImperialPalace",   "start": "2026-05-28", "end": "2026-06-25"},
]

def to_ts(d):
    return int(datetime.strptime(d, "%Y-%m-%d").timestamp())

for v in VERSIONS:
    fname = os.path.join(OUTPUT_DIR, f"{v['name']}.json")
    if os.path.exists(fname):
        size_kb = os.path.getsize(fname) / 1024
        print(f"[SKIP] {v['name']}: already exists ({size_kb:.0f} KB)")
        continue

    print(f"[FETCH] {v['name']}: {v['start']} ~ {v['end']}")
    collected = []
    cursor = "*"
    start_ts = to_ts(v["start"])
    end_ts = to_ts(v["end"])
    pages = 0

    while True:
        params = {
            "json": 1, "cursor": cursor, "num_per_page": 100,
            "start_date": start_ts, "end_date": end_ts,
            "date_range_type": "include",
            "filter": "recent", "language": "all",
            "review_type": "all", "purchase_type": "all",
        }
        try:
            r = requests.get(API_URL, params=params, timeout=30)
            data = r.json()
        except Exception as e:
            print(f"  ERROR: {e}, retrying in 3s...")
            time.sleep(3)
            continue

        if data.get("success") != 1:
            print(f"  API fail: {data}")
            break

        reviews = data.get("reviews", [])
        if not reviews:
            break

        collected.extend(reviews)
        pages += 1
        cursor = data.get("cursor", "")
        if not cursor or cursor == "*":
            break

        if pages % 50 == 0:
            print(f"  ... {len(collected)} reviews ({pages} pages)")

        time.sleep(1.5)

    print(f"  DONE: {len(collected)} reviews ({pages} pages)")

    with open(fname, "w", encoding="utf-8") as f:
        json.dump(collected, f, ensure_ascii=False, indent=2)

print("\n=== All versions fetched ===")
