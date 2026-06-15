"""
Steam 评论分层抽样爬取 — 燕云十六声 (App 3564740)
混合分配: 每层 >=200 保底 + 比例分配，总计 10000 条
"""
import requests, json, time, os
from datetime import datetime

APP_ID = 3564740
API_URL = f"https://store.steampowered.com/appreviews/{APP_ID}"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "reviews_raw")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 混合分配方案 (从 population_proportions.json 加载)
VERSIONS = [
    {"name": "V1.0_Launch",           "start": "2025-11-16", "end": "2025-11-30", "n_pos": 5709, "n_neg": 690},
    {"name": "V1.1_TimelessBonds",    "start": "2025-12-11", "end": "2025-12-25", "n_pos": 1059, "n_neg": 158},
    {"name": "V1.2_LiveToGame",       "start": "2026-01-08", "end": "2026-01-22", "n_pos": 579,  "n_neg": 116},
    {"name": "V1.3_SpringBliss",      "start": "2026-02-06", "end": "2026-02-20", "n_pos": 329,  "n_neg": 82},
    {"name": "V1.4_HomeAfar",         "start": "2026-03-06", "end": "2026-03-20", "n_pos": 303,  "n_neg": 76},
    {"name": "V1.5_AsSnowFalls",      "start": "2026-04-02", "end": "2026-04-16", "n_pos": 281,  "n_neg": 86},
    {"name": "V1.6_FlowsOfDreams",    "start": "2026-04-30", "end": "2026-05-13", "n_pos": 218,  "n_neg": 76},
    {"name": "V1.7_ImperialPalace",   "start": "2026-05-28", "end": "2026-05-30", "n_pos": 217,  "n_neg": 21},
]


def to_ts(d):
    return int(datetime.strptime(d, "%Y-%m-%d").timestamp())


def fetch_reviews(version_info, review_type, target_n):
    """爬取指定版本窗口和类型的评论，直到满足目标数量"""
    collected = []
    cursor = "*"
    start_ts = to_ts(version_info["start"])
    end_ts = to_ts(version_info["end"])

    while len(collected) < target_n:
        params = {
            "json": 1, "cursor": cursor, "num_per_page": 100,
            "start_date": start_ts, "end_date": end_ts,
            "date_range_type": "include",
            "filter": "recent", "language": "all",
            "review_type": review_type, "purchase_type": "all",
        }
        try:
            r = requests.get(API_URL, params=params, timeout=30)
            data = r.json()
        except Exception as e:
            print(f"  ERROR: {e}, retrying...")
            time.sleep(3)
            continue

        if data.get("success") != 1:
            print(f"  API fail: {data}")
            break

        reviews = data.get("reviews", [])
        if not reviews:
            break

        # 只取需要的字段，保持数据量小
        for rev in reviews:
            author = rev.get("author", {})
            collected.append({
                "recommendationid": rev["recommendationid"],
                "steam_id": author.get("steamid", ""),
                "review": rev.get("review", ""),
                "voted_up": rev.get("voted_up", False),
                "language": rev.get("language", ""),
                "timestamp_created": rev.get("timestamp_created", 0),
                "timestamp_updated": rev.get("timestamp_updated", 0),
                "playtime_forever": author.get("playtime_forever", 0),
                "playtime_last_two_weeks": author.get("playtime_last_two_weeks", 0),
                "playtime_at_review": author.get("playtime_at_review", 0),
                "last_played": author.get("last_played", 0),
                "num_games_owned": author.get("num_games_owned", 0),
                "num_reviews": author.get("num_reviews", 0),
                "steam_purchase": rev.get("steam_purchase", False),
                "received_for_free": rev.get("received_for_free", False),
                "written_during_early_access": rev.get("written_during_early_access", False),
                "votes_up": rev.get("votes_up", 0),
                "votes_funny": rev.get("votes_funny", 0),
                "comment_count": rev.get("comment_count", 0),
                "weighted_vote_score": rev.get("weighted_vote_score", "0"),
            })

        cursor = data.get("cursor", "")
        if not cursor:
            break

        time.sleep(1.5)  # 礼貌延迟

    return collected


def main():
    total_collected = 0
    summary = []

    for ver in VERSIONS:
        name = ver["name"]
        print(f"\n{'='*60}")
        print(f"[{name}] {ver['start']} → {ver['end']}")

        all_reviews = []

        # Positive reviews
        if ver["n_pos"] > 0:
            print(f"  Fetching {ver['n_pos']} positive reviews...")
            pos = fetch_reviews(ver, "positive", ver["n_pos"])
            print(f"  Got {len(pos)} positive")
            all_reviews.extend(pos)

        # Negative reviews
        if ver["n_neg"] > 0:
            print(f"  Fetching {ver['n_neg']} negative reviews...")
            neg = fetch_reviews(ver, "negative", ver["n_neg"])
            print(f"  Got {len(neg)} negative")
            all_reviews.extend(neg)

        # 保存
        fname = f"{name}.json"
        path = os.path.join(OUTPUT_DIR, fname)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(all_reviews, f, ensure_ascii=False, indent=2)

        print(f"  Saved {len(all_reviews)} reviews → {fname}")
        summary.append({"version": name, "count": len(all_reviews)})
        total_collected += len(all_reviews)

    print(f"\n{'='*60}")
    print(f"TOTAL: {total_collected} reviews across {len(VERSIONS)} versions")
    for s in summary:
        print(f"  {s['version']}: {s['count']}")
    with open(os.path.join(OUTPUT_DIR, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
