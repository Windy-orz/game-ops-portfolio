"""
模块 B — 提取 TapTap V1.1 窗口数据
====================================
从 module_a 的 LLM 标注数据中提取 2025-12-17 至 2025-12-25 的评论，
对应 Steam V1.1 (Timeless Bonds) 版本窗口，供跨平台对比使用。

用法: python scripts/extract_taptap_window.py
"""

import pandas as pd
import os, sys
from collections import Counter

# 路径配置
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

# 输入: module_a 的 LLM 标注数据
MODULE_A_DIR = os.path.join(os.path.dirname(BASE_DIR), "module_a_taptap")
INPUT_FILE = os.path.join(MODULE_A_DIR, "data", "sentiment_full_llm.csv")
OUTPUT_FILE = os.path.join(DATA_DIR, "taptap_v1.1_window.csv")

# V1.1 窗口（与 Steam V1.1 12.11-12.25 的最大交集）
WINDOW_START = "2025-12-17"
WINDOW_END = "2025-12-25"


def main():
    print(f"读取 TapTap LLM 标注数据: {INPUT_FILE}")
    df = pd.read_csv(INPUT_FILE)
    print(f"  全量评论数: {len(df)}")

    # 时间范围筛选
    df["发布时间_dt"] = pd.to_datetime(df["发布时间"])
    mask = (df["发布时间_dt"] >= WINDOW_START) & (df["发布时间_dt"] <= f"{WINDOW_END} 23:59:59")
    window = df[mask].copy()
    window = window.drop(columns=["发布时间_dt"])

    print(f"  V1.1 窗口 ({WINDOW_START} ~ {WINDOW_END}): {len(window)} 条")

    if len(window) == 0:
        print("ERROR: 窗口内无数据！")
        sys.exit(1)

    # 添加平台和语言标识
    window["platform"] = "TapTap"
    window["language"] = "chinese"

    # 计算统计
    total = len(window)
    positive = (window["评分"] >= 3).sum()
    positive_pct = positive / total * 100
    llm_negative = (window["llm_sentiment"] < 0).sum()
    llm_negative_pct = llm_negative / total * 100
    sarcasm_count = (window["llm_sarcasm"] == True).sum()
    sarcasm_pct = sarcasm_count / total * 100
    avg_sentiment = window["llm_sentiment"].mean()

    # 每日分布
    window_day = window.copy()
    window_day["日期"] = pd.to_datetime(window_day["发布时间"]).dt.date
    daily = window_day.groupby("日期").agg(
        评论数=("评分", "count"),
        平均评分=("评分", "mean"),
        LLM情感均分=("llm_sentiment", "mean"),
        反讽率=("llm_sarcasm", lambda x: (x == True).mean())
    ).round(3)

    # 议题统计
    all_topics = []
    for topics_str in window["llm_topics"].dropna():
        for t in str(topics_str).split(","):
            t = t.strip()
            if t:
                all_topics.append(t)
    topic_counter = Counter(all_topics)

    # 情绪统计
    emotion_counter = Counter(window["llm_emotion"].dropna())

    # 输出
    print(f"\n{'='*60}")
    print(f"  TapTap V1.1 窗口统计")
    print(f"{'='*60}")
    print(f"  评论数:       {total}")
    print(f"  好评率(>=3星): {positive}/{total} = {positive_pct:.1f}%")
    print(f"  LLM负面率:    {llm_negative}/{total} = {llm_negative_pct:.1f}%")
    print(f"  反讽率:       {sarcasm_count}/{total} = {sarcasm_pct:.1f}%")
    print(f"  情感均分:     {avg_sentiment:.3f}")
    print(f"")
    print(f"  每日趋势:")
    for date, row in daily.iterrows():
        bar = "█" * int(row["评论数"] / 5)
        print(f"    {date}: {int(row['评论数']):4d}条 | 评分{row['平均评分']:.2f} | 情感{row['LLM情感均分']:.3f} | 反讽{row['反讽率']:.1%} {bar}")
    print(f"")
    print(f"  Top 议题:")
    for topic, count in topic_counter.most_common(10):
        print(f"    {topic}: {count} ({count/total*100:.1f}%)")
    print(f"")
    print(f"  情绪分布:")
    for emotion, count in emotion_counter.most_common():
        print(f"    {emotion}: {count} ({count/total*100:.1f}%)")

    # 保存
    window.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
    print(f"\n>>> 数据已保存: {OUTPUT_FILE}")
    print(f"   列: {list(window.columns)}")

    # 与全量对比
    print(f"\n{'='*60}")
    print(f"  V1.1窗口 vs 全量对比")
    print(f"{'='*60}")
    df_full = pd.read_csv(INPUT_FILE)
    print(f"  指标           | V1.1窗口    | 全量(P0-P3)")
    print(f"  {'─'*45}")
    print(f"  评论数         | {total:5d}      | {len(df_full):5d}")
    print(f"  好评率         | {positive_pct:5.1f}%     | {(df_full['评分']>=3).sum()/len(df_full)*100:5.1f}%")
    print(f"  LLM负面率      | {llm_negative_pct:5.1f}%     | {(df_full['llm_sentiment']<0).sum()/len(df_full)*100:5.1f}%")
    print(f"  反讽率         | {sarcasm_pct:5.1f}%     | {(df_full['llm_sarcasm']==True).sum()/len(df_full)*100:5.1f}%")
    print(f"  情感均分       | {avg_sentiment:+.3f}     | {df_full['llm_sentiment'].mean():+.3f}")


if __name__ == "__main__":
    main()
