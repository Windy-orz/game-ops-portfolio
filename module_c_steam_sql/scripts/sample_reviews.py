"""
分层随机抽样 v2 — 每个版本内部独立分层+随机抽样
用法: python scripts/sample_reviews.py
"""
import json, os, random
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL_DIR = os.path.join(BASE, "data", "reviews_full")
SAMPLED_DIR = os.path.join(BASE, "data", "reviews_sampled")
os.makedirs(SAMPLED_DIR, exist_ok=True)

# 抽样目标（每版本每语言组）
TARGETS = {"chinese": 300, "english": 500, "other": 200}
MIN_PER_GROUP = 30

random.seed(42)

for fname in sorted(os.listdir(FULL_DIR)):
    if not fname.endswith(".json"):
        continue

    version = fname.replace(".json", "")
    print(f"\n{'='*50}")
    print(f"  {version}")
    print(f"{'='*50}")

    with open(os.path.join(FULL_DIR, fname), "r", encoding="utf-8") as f:
        all_reviews = json.load(f)

    # 按语言分组
    groups = {"chinese": [], "english": [], "other": []}
    for rev in all_reviews:
        lang = rev.get("language", "english")
        if lang in ("schinese", "tchinese"):
            groups["chinese"].append(rev)
        elif lang == "english":
            groups["english"].append(rev)
        else:
            groups["other"].append(rev)

    print(f"  Total: {len(all_reviews)} (CN:{len(groups['chinese'])} EN:{len(groups['english'])} OT:{len(groups['other'])})")

    # 每组内随机抽样，保持正负比例
    sampled = []
    for grp_name, grp_reviews in groups.items():
        if not grp_reviews:
            continue

        pos = [r for r in grp_reviews if r.get("voted_up", False)]
        neg = [r for r in grp_reviews if not r.get("voted_up", False)]
        orig_pos_pct = len(pos) / len(grp_reviews) if grp_reviews else 0

        # 确定抽样数量
        target_total = min(TARGETS[grp_name], len(grp_reviews))
        target_total = max(target_total, MIN_PER_GROUP)
        target_total = min(target_total, len(grp_reviews))  # 不能超过总量

        n_pos = max(1, round(target_total * orig_pos_pct))
        n_neg = target_total - n_pos

        # 随机抽样
        sampled_pos = random.sample(pos, min(n_pos, len(pos)))
        sampled_neg = random.sample(neg, min(n_neg, len(neg)))

        sampled.extend(sampled_pos)
        sampled.extend(sampled_neg)

        samp_pos_pct = len(sampled_pos) / (len(sampled_pos) + len(sampled_neg)) if (sampled_pos or sampled_neg) else 0
        print(f"  {grp_name:8s}: {len(grp_reviews):5d} total → sampled {len(sampled_pos)}+{len(sampled_neg)}={len(sampled_pos)+len(sampled_neg)} (pos {samp_pos_pct:.0%})")

    random.shuffle(sampled)

    out_path = os.path.join(SAMPLED_DIR, fname)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(sampled, f, ensure_ascii=False, indent=2)

    print(f"  => Saved {len(sampled)} reviews to {out_path}")
