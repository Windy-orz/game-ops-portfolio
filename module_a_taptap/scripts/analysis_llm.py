"""
燕云十六声舆情分析 v2.0 — 基于全量 LLM 标注
生成 7 张分析图表，展示运营风波全貌
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import platform
import os
import re
from matplotlib.colors import LinearSegmentedColormap

# ==================== 配置 ====================
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_FILE = os.path.join(BASE_DIR, "data", "sentiment_full_llm.csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "charts")
os.makedirs(OUTPUT_DIR, exist_ok=True)
# ===============================================

QING_COLORS = {
    'stone': '#4A6B7D', 'accent': '#6B8FA3', 'warm': '#C4A882',
    'jade': '#7A9E8A', 'paper': '#E3E9EE', 'deep': '#364B5C',
    'mist': '#A8C5D6',
}

system_name = platform.system()
if system_name == "Windows":
    plt.rcParams['font.sans-serif'] = ['SimHei']
elif system_name == "Darwin":
    plt.rcParams['font.sans-serif'] = ['Arial Unicode MS']
else:
    plt.rcParams['font.sans-serif'] = ['DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

os.makedirs(OUTPUT_DIR, exist_ok=True)

# ==================== 辅助函数 ====================

def assign_phase(date_obj):
    ds = date_obj.strftime('%Y-%m-%d')
    if '2025-12-17' <= ds <= '2025-12-23':  return 'P0_预告期'
    elif '2025-12-24' <= ds <= '2025-12-26': return 'P1_爆发期'
    elif '2025-12-27' <= ds <= '2025-12-30': return 'P2_公告后'
    elif '2025-12-31' <= ds <= '2026-01-14': return 'P3_回落期'
    else: return 'Out_of_Scope'

PHASE_LABELS = {
    'P0_预告期': 'P0 预告期\n12.17-23(167条)',
    'P1_爆发期': 'P1 爆发期\n12.24-26(1860条)',
    'P2_公告后': 'P2 公告后\n12.27-30(1700条)',
    'P3_回落期': 'P3 回落期\n12.31-01.14(1029条)',
}

TOPIC_DISPLAY = {
    '运营作死': '官方处理/运营态度',
    '物化媚男': '时装价值观争议',
    '设定违和': '设定违和(审美)',
    '改进诉求': '改进诉求',
    '群体对立': '群体对立',
    '其他': '其他',
}

# 深度词汇（复用 analysis_insight.py 的逻辑）
DEEP_KEYWORDS = ['少东家','苍生无言','黑财神','滹沱','中渡桥','世界观','宋代','违和','出戏','布料','材质','物理','碰撞','穿模','染色','裁造','剧情','文案','探索','解谜','战斗','手感','端游','PC','电脑']
NEWBIE_KEYWORDS = ['进不去','打不开','闪退','黑屏','下载','安装','登录','验证码','实名','卡顿','发热','掉帧','网络','连接']

def classify_users(df):
    """两阶段用户分群：>2h百分位, 0-2h文本特征"""
    import pandas as pd
    df = df.copy()
    known = df[df['游戏时长(小时)'] > 2]
    labels = ['新用户(≤P25)','体验用户(P25-P50)','深度用户(P50-P75)','核心用户(>P75)']
    known['UserType'] = pd.qcut(known['游戏时长(小时)'], 4, labels=labels)

    low = df[df['游戏时长(小时)'] <= 2]
    def classify_0_2h(row):
        text = str(row['内容']).lower()
        if any(w in text for w in DEEP_KEYWORDS) and len(text) >= 50:
            return 'PC端疑似(0-2h深词)'
        else:
            return '其他低时长(0-2h)'
    low['UserType'] = low.apply(classify_0_2h, axis=1)
    return pd.concat([known, low])

def classify_device(device_str):
    s = str(device_str).lower()
    ios_kw = ['iphone', 'ipad', 'ios', 'apple']
    android_kw = ['huawei', 'xiaomi', 'oppo', 'vivo', 'samsung', 'oneplus',
                  'nubia', 'realme', 'honor', 'redmi', 'poco', 'motorola',
                  'lenovo', 'meizu', '黑鲨', '华为', '小米', '三星', '一加',
                  '荣耀', '红魔', '魅族', '联想']
    if any(k in s for k in ios_kw): return 'iOS'
    if any(k in s for k in android_kw): return 'Android'
    return '其他/未知'

def llm_classify(score):
    if score > 0.1: return '正面'
    elif score < -0.1: return '负面'
    else: return '中性'

# ==================== 主流程 ====================

def main():
    print("[Phase] 加载 LLM 标注数据...")
    try:
        df = pd.read_csv(INPUT_FILE)
    except FileNotFoundError:
        print(f"[ERR] 找不到 {INPUT_FILE}")
        print("  请先运行 full_llm_annotate.py 完成全量标注")
        return

    if 'llm_sentiment' not in df.columns or df['llm_sentiment'].notna().sum() == 0:
        print("[ERR] 数据中没有 LLM 标注结果")
        print("  请先运行 full_llm_annotate.py")
        return

    print(f"   共 {len(df)} 条，LLM 有效标注 {df['llm_sentiment'].notna().sum()} 条")

    # 预处理
    df['发布时间'] = pd.to_datetime(df['发布时间'])
    df['Phase'] = df['发布时间'].apply(assign_phase)
    df = df[df['Phase'] != 'Out_of_Scope'].copy()
    df = classify_users(df)
    df['DeviceType'] = df['设备'].apply(classify_device)
    df['llm_class'] = df['llm_sentiment'].apply(llm_classify)
    df['日期'] = df['发布时间'].dt.date

    # 处理 llm_sarcasm —— 可能是 bool 或 str
    df['llm_sarcasm'] = df['llm_sarcasm'].apply(
        lambda x: True if x == True or str(x).lower() == 'true' else False
    )

    # 展开 topics（逗号分隔的字符串）
    def split_topics(val):
        if pd.isna(val) or str(val).strip() == '':
            return []
        return [t.strip() for t in str(val).split(',') if t.strip()]

    df['llm_topics_list'] = df['llm_topics'].apply(split_topics)

    phase_order = ['P0_预告期', 'P1_爆发期', 'P2_公告后', 'P3_回落期']
    user_order = ['新用户(≤P25)', '体验用户(P25-P50)', '深度用户(P50-P75)', '核心用户(>P75)', 'PC端疑似(0-2h深词)']

    # ==================== 01 每日舆情脉搏 ====================
    print("\n[Chart] 01/07: 每日舆情脉搏...")
    daily = df.groupby('日期').agg(
        评论数=('llm_sentiment', 'count'),
        均分=('llm_sentiment', 'mean'),
        评分平均=('评分', 'mean'),
        反讽率=('llm_sarcasm', 'mean'),
    ).reset_index()
    daily['日期'] = pd.to_datetime(daily['日期'])

    fig, ax1 = plt.subplots(figsize=(16, 6))
    bars = ax1.bar(daily['日期'], daily['评论数'], color=QING_COLORS['paper'],
                   edgecolor=QING_COLORS['stone'], linewidth=0.3, alpha=0.9, label='日评论数')
    ax1.set_ylabel('日评论数', fontsize=12, color=QING_COLORS['stone'])
    ax1.tick_params(axis='y', labelcolor=QING_COLORS['stone'])

    ax2 = ax1.twinx()
    ax2.plot(daily['日期'], daily['均分'], color=QING_COLORS['accent'], linewidth=2,
             marker='o', markersize=4, label='LLM情感均分')
    ax2.axhline(y=0, color=QING_COLORS['warm'], linestyle='--', alpha=0.6, linewidth=1)
    ax2.set_ylabel('LLM 情感均分 (-1~1)', fontsize=12, color=QING_COLORS['accent'])
    ax2.tick_params(axis='y', labelcolor=QING_COLORS['accent'])
    ax2.set_ylim(-1.05, 0.3)

    # 四阶段背景色
    phase_bg_colors = {
        'P0_预告期': '#F0EDE5',   # 浅灰绿 — 预告期
        'P1_爆发期': '#F5E4E1',   # 浅朱砂 — 爆发期
        'P2_公告后': '#FDF0E6',   # 浅琥珀 — 公告后
        'P3_回落期': '#E8EAEF',   # 浅青灰 — 回落期
    }
    phase_ranges = [
        ('P0_预告期', '2025-12-17', '2025-12-23'),
        ('P1_爆发期', '2025-12-24', '2025-12-26'),
        ('P2_公告后', '2025-12-27', '2025-12-30'),
        ('P3_回落期', '2025-12-31', '2026-01-14'),
    ]
    for phase, start, end in phase_ranges:
        ax1.axvspan(pd.Timestamp(start), pd.Timestamp(end),
                     facecolor=phase_bg_colors[phase], alpha=0.6, zorder=0)
        mid = pd.Timestamp(start) + (pd.Timestamp(end) - pd.Timestamp(start)) / 2
        ax1.text(mid, ax1.get_ylim()[1] * 0.95, phase.replace('_', ' '),
                 fontsize=9, color='#888', ha='center', va='top', fontweight='bold')

    # 标注事件
    events = {
        '2025-12-24': ('争议爆发', -0.95),
        '2025-12-27': ('官方公告', -0.85),
    }
    for date_str, (label, ypos) in events.items():
        d = pd.Timestamp(date_str)
        ax2.axvline(x=d, color=QING_COLORS['accent'], linestyle=':', alpha=0.9, linewidth=1.5)
        ax2.text(d, ypos, f' {label}', fontsize=10, color=QING_COLORS['accent'],
                 fontweight='bold', va='top')

    ax1.set_title('飞白成诗事件：每日舆情脉搏（LLM情感分析）', fontsize=15, pad=18)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '01_每日舆情脉搏.png'), dpi=300)
    plt.close(fig)
    print("   -> 01_每日舆情脉搏.png")

    # ==================== 02 评分结构变化 LLM版 ====================
    print("[Chart] 02/07: LLM评分结构变化...")
    llm_phase_class = df.groupby(['Phase', 'llm_class']).size().unstack(fill_value=0)
    cols = ['负面', '中性', '正面']
    existing = [c for c in cols if c in llm_phase_class.columns]
    llm_phase_class = llm_phase_class[existing]
    llm_pct = llm_phase_class.div(llm_phase_class.sum(axis=1), axis=0) * 100

    color_map = {'负面': QING_COLORS['accent'], '中性': QING_COLORS['warm'], '正面': QING_COLORS['stone']}
    cur_colors = [color_map[c] for c in existing]

    fig, ax = plt.subplots(figsize=(10, 6))
    # 按 phase_order 排序
    llm_pct_ordered = llm_pct.reindex([p for p in phase_order if p in llm_pct.index])
    llm_pct_ordered.plot(kind='bar', stacked=True, color=cur_colors, ax=ax, edgecolor='white', linewidth=0.5)
    ax.set_title('飞白成诗事件：各阶段 LLM 情感结构变化', fontsize=14, pad=20)
    ax.set_ylabel('占比 (%)')
    ax.set_xlabel('')
    ax.set_xticklabels([PHASE_LABELS.get(p, p) for p in llm_pct_ordered.index], rotation=0, fontsize=9)
    ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left', frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '02_评分结构变化_LLM版.png'), dpi=300)
    plt.close(fig)
    print("   -> 02_评分结构变化_LLM版.png")

    # ==================== 03 情绪演变堆叠面积图 ====================
    print("[Chart] 03/07: 情绪演变...")
    emotion_order = ['愤怒', '讽刺', '失望', '克制', '支持', '中性']
    emotion_colors = {
        '愤怒': QING_COLORS['accent'],
        '讽刺': '#8B2252',        # 深玫红
        '失望': QING_COLORS['warm'],
        '克制': QING_COLORS['stone'],
        '支持': QING_COLORS['jade'],
        '中性': QING_COLORS['paper'],
    }

    # LLM原始标签映射到展示标签
    df['llm_emotion_display'] = df['llm_emotion'].replace({'理性': '克制'})
    emotion_phase = df.groupby(['Phase', 'llm_emotion_display']).size().unstack(fill_value=0)
    emotion_phase = emotion_phase.reindex([p for p in phase_order if p in emotion_phase.index])
    existing_e = [e for e in emotion_order if e in emotion_phase.columns]
    emotion_pct = emotion_phase[existing_e].div(emotion_phase[existing_e].sum(axis=1), axis=0) * 100

    fig, ax = plt.subplots(figsize=(12, 6))
    x = range(len(emotion_pct))
    bottom = np.zeros(len(emotion_pct))
    for emotion in existing_e:
        vals = emotion_pct[emotion].values
        ax.fill_between(x, bottom, bottom + vals, label=emotion,
                        color=emotion_colors.get(emotion, QING_COLORS['paper']), alpha=0.85)
        # 在区域中间标注百分比
        for i in range(len(vals)):
            if vals[i] > 5:
                ax.text(i, bottom[i] + vals[i]/2, f'{vals[i]:.0f}%',
                        ha='center', va='center', fontsize=8, fontweight='bold')
        bottom += vals

    ax.set_xticks(x)
    ax.set_xticklabels([PHASE_LABELS.get(p, p) for p in emotion_pct.index], fontsize=9)
    ax.set_ylabel('占比 (%)', fontsize=12)
    ax.set_title('飞白成诗事件：各阶段情绪演变', fontsize=14, pad=20)
    ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left', frameon=False)
    ax.set_ylim(0, 105)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '03_情绪演变_堆叠面积.png'), dpi=300)
    plt.close(fig)
    print("   -> 03_情绪演变_堆叠面积.png")

    # ==================== 04 议题热力图 LLM版 ====================
    print("[Chart] 04/07: LLM议题热力图...")
    df_exploded = df.explode('llm_topics_list')
    df_exploded = df_exploded[df_exploded['llm_topics_list'].notna() & (df_exploded['llm_topics_list'] != '')]
    topic_phase = df_exploded.groupby(['Phase', 'llm_topics_list']).size().unstack(fill_value=0)
    topic_phase = topic_phase.reindex([p for p in phase_order if p in topic_phase.index])

    if not topic_phase.empty:
        # 按总频次排序取 Top 6
        topic_totals = topic_phase.sum().sort_values(ascending=False)
        top_topics = topic_totals.head(6).index.tolist()
        topic_phase_top = topic_phase[top_topics]

        fig, ax = plt.subplots(figsize=(11, 5.5))
        tang_cmap = LinearSegmentedColormap.from_list("tang",
                                                       [QING_COLORS['paper'], QING_COLORS['warm'], QING_COLORS['accent']])
        sns.heatmap(topic_phase_top.T, annot=True, fmt='d', cmap=tang_cmap,
                    linewidths=1, linecolor='white', ax=ax)
        ax.set_title('LLM 议题热度分布（各阶段命中数）', fontsize=14, pad=20)
        ax.set_xlabel('')
        ax.set_xticklabels([PHASE_LABELS.get(p, p) for p in topic_phase_top.index], rotation=0, fontsize=9)
        ax.set_yticklabels([TOPIC_DISPLAY.get(t, t) for t in topic_phase_top.columns], rotation=0, fontsize=10)
        ax.set_ylabel('')
        fig.tight_layout()
        fig.savefig(os.path.join(OUTPUT_DIR, '04_议题热力图_LLM版.png'), dpi=300)
        print("   -> 04_议题热力图_LLM版.png")
    else:
        print("   [WARN] 无议题数据，跳过")
    plt.close('all')

    # ==================== 05 反讽时间线 ====================
    print("[Chart] 05/07: 反讽时间线...")
    daily_sarcasm = df.groupby('日期').agg(
        评论数=('llm_sarcasm', 'count'),
        反讽率=('llm_sarcasm', 'mean'),
        反讽数=('llm_sarcasm', 'sum'),
    ).reset_index()
    daily_sarcasm['日期'] = pd.to_datetime(daily_sarcasm['日期'])
    daily_sarcasm['反讽率'] *= 100

    fig, ax1 = plt.subplots(figsize=(16, 6))
    ax1.bar(daily_sarcasm['日期'], daily_sarcasm['评论数'], color=QING_COLORS['paper'],
            edgecolor=QING_COLORS['stone'], linewidth=0.2, alpha=0.8)
    ax1.set_ylabel('日评论数', fontsize=12, color=QING_COLORS['stone'])

    ax2 = ax1.twinx()
    ax2.plot(daily_sarcasm['日期'], daily_sarcasm['反讽率'], color=QING_COLORS['accent'],
             linewidth=2, marker='.', markersize=4)
    ax2.set_ylabel('反讽占比 (%)', fontsize=12, color=QING_COLORS['accent'])
    ax2.set_ylim(0, max(daily_sarcasm['反讽率']) * 1.3)

    ax1.set_title('飞白成诗事件：反讽评论每日占比变化', fontsize=15, pad=18)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '05_反讽时间线.png'), dpi=300)
    plt.close(fig)
    print("   -> 05_反讽时间线.png")

    # ==================== 06 玩家群体 × 真实情感 ====================
    print("[Chart] 06/07: 玩家群体情感...")
    user_order_existing = [u for u in user_order if u in df['UserType'].unique()]

    fig, ax = plt.subplots(figsize=(10, 6))
    box_palette = [QING_COLORS['stone'], QING_COLORS['jade'], QING_COLORS['warm'], QING_COLORS['accent']]
    sns.boxplot(x='UserType', y='llm_sentiment', data=df, order=user_order_existing,
                hue='UserType', palette=box_palette[:len(user_order_existing)],
                legend=False, linewidth=1.5, ax=ax,
                flierprops=dict(marker='o', markersize=3, alpha=0.3))

    # 标注每组反讽率和用户数
    for i, ut in enumerate(user_order_existing):
        sub = df[df['UserType'] == ut]
        sarc_rate = sub['llm_sarcasm'].mean() * 100
        n = len(sub)
        ax.text(i, -1.15, f'n={n}\n反讽{sarc_rate:.0f}%', ha='center', fontsize=9,
                color=QING_COLORS['accent'], fontweight='bold')

    ax.axhline(y=0, color=QING_COLORS['warm'], linestyle='--', alpha=0.5)
    ax.set_ylim(-1.3, 1.3)
    ax.set_title('不同游戏时长玩家的 LLM 情感分分布', fontsize=14, pad=20)
    ax.set_xlabel('')
    ax.set_ylabel('LLM 情感分数 (-1~1)', fontsize=12)
    ax.grid(axis='y', linestyle='--', alpha=0.4, color=QING_COLORS['stone'])
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '06_玩家群体情感.png'), dpi=300)
    plt.close(fig)
    print("   -> 06_玩家群体情感.png")

    # ==================== 07 设备平台差异 ====================
    print("[Chart] 07/07: 设备平台差异...")
    device_order = ['Android', 'iOS', '其他/未知']
    device_existing = [d for d in device_order if d in df['DeviceType'].unique()]

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # 左：平台情感分箱线图
    ax = axes[0]
    device_palette = [QING_COLORS['jade'], QING_COLORS['stone'], QING_COLORS['paper']]
    sns.boxplot(x='DeviceType', y='llm_sentiment', data=df, order=device_existing,
                hue='DeviceType', palette=device_palette[:len(device_existing)],
                legend=False, linewidth=1.5, ax=ax)
    for i, dt in enumerate(device_existing):
        sub = df[df['DeviceType'] == dt]
        ax.text(i, -1.15, f'n={len(sub)}', ha='center', fontsize=9, color=QING_COLORS['stone'])
    ax.axhline(y=0, color=QING_COLORS['warm'], linestyle='--', alpha=0.5)
    ax.set_ylim(-1.3, 1.3)
    ax.set_title('不同平台 LLM 情感分分布', fontsize=13)
    ax.set_xlabel('')
    ax.set_ylabel('LLM 情感分数')
    ax.grid(axis='y', linestyle='--', alpha=0.4)

    # 右：平台反讽率柱状图
    ax = axes[1]
    sarcasm_by_device = df.groupby('DeviceType').agg(
        反讽率=('llm_sarcasm', 'mean'),
        评论数=('llm_sarcasm', 'count'),
    ).reindex(device_existing)
    sarcasm_by_device['反讽率'] *= 100
    bars = ax.bar(range(len(device_existing)), sarcasm_by_device['反讽率'],
                  color=[QING_COLORS['jade'], QING_COLORS['stone'], QING_COLORS['warm']],
                  edgecolor='white', linewidth=1.5)
    for i, (_, row) in enumerate(sarcasm_by_device.iterrows()):
        ax.text(i, row['反讽率'] + 0.5, f"{row['反讽率']:.1f}%\n(n={int(row['评论数'])})",
                ha='center', fontsize=11, fontweight='bold')
    ax.set_xticks(range(len(device_existing)))
    ax.set_xticklabels(device_existing, fontsize=12)
    ax.set_title('各平台反讽评论占比', fontsize=13)
    ax.set_ylabel('反讽率 (%)')
    ax.set_ylim(0, max(sarcasm_by_device['反讽率']) * 1.25 if len(sarcasm_by_device) > 0 else 100)

    fig.suptitle('飞白成诗事件：设备平台差异分析', fontsize=15, y=1.02)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, '07_设备平台差异.png'), dpi=300)
    plt.close(fig)
    print("   -> 07_设备平台差异.png")

    # ==================== 摘要 ====================
    print("\n" + "=" * 50)
    print("          LLM 舆情分析摘要")
    print("=" * 50)
    print(f"  总评论: {len(df)}")
    print(f"  LLM 负面率: {(df['llm_class']=='负面').mean()*100:.1f}%")
    print(f"  LLM 反讽率: {df['llm_sarcasm'].mean()*100:.1f}%")
    print(f"  情感均分: {df['llm_sentiment'].mean():.3f}")
    print(f"  愤怒: {(df['llm_emotion']=='愤怒').mean()*100:.1f}%  "
          f"讽刺: {(df['llm_emotion']=='讽刺').mean()*100:.1f}%  "
          f"失望: {(df['llm_emotion']=='失望').mean()*100:.1f}%")

    # 议题 Top 3
    all_topics = [t for topics in df['llm_topics_list'] for t in topics]
    from collections import Counter
    tc = Counter(all_topics)
    tc_display = Counter()
    for t, c in tc.most_common(10):
        tc_display[TOPIC_DISPLAY.get(t, t)] = c
    print(f"  议题 Top3: {', '.join(f'{t}({c})' for t,c in tc_display.most_common(3))}")

    print(f"\n[OK] 所有图表已保存至 {os.path.abspath(OUTPUT_DIR)}")


if __name__ == "__main__":
    main()
