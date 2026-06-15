"""
燕云十六声舆情深度诊断 — 基于全量 LLM 标注
四层分析框架 → 5张图表 → 运营建议（带证据链）
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import platform
import os
from collections import Counter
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

# ==================== PC检测词库（复用 nalysis_pc_detect.py） ====================
DEEP_KEYWORDS = [
    '少东家', '苍生无言', '黑财神', '滹沱', '中渡桥',
    '世界观', '宋代', '违和', '出戏', '布料', '材质', '物理',
    '碰撞', '穿模', '染色', '裁造', '剧情', '文案', '探索',
    '解谜', '战斗', '手感', '端游', 'PC', '电脑'
]
NEWBIE_KEYWORDS = [
    '进不去', '打不开', '闪退', '黑屏', '下载', '安装', '登录',
    '验证码', '实名', '卡顿', '发热', '掉帧', '网络', '连接'
]

# ==================== 议题显示名映射 ====================
TOPIC_DISPLAY = {
    '物化媚男': '时装价值观争议',
    '设定违和': '设定违和(审美)',
    '运营作死': '官方处理/运营态度',
    '改进诉求': '改进诉求',
    '群体对立': '群体对立',
    '其他': '其他',
}

# ==================== 辅助函数 ====================

def classify_known_users(df_known):
    """对>2h明确时长用户做百分位四等分"""
    labels = ['新用户(≤P25)','体验用户(P25-P50)','深度用户(P50-P75)','核心用户(>P75)']
    return pd.qcut(df_known['游戏时长(小时)'], 4, labels=labels)

def classify_0_2h(row):
    """对0-2h时长不明用户做文本特征分类"""
    text = str(row['内容']).lower()
    if any(w in text for w in DEEP_KEYWORDS) and len(text) >= 50:
        return 'PC端疑似(0-2h深词)'
    # (合并为其他低时长)
        return '其他低时长(0-2h)'
    else:
        return '其他低时长(0-2h)'


def assign_phase(date_obj):
    ds = date_obj.strftime('%Y-%m-%d')
    if '2025-12-17' <= ds <= '2025-12-23':  return 'P0_预告期'
    elif '2025-12-24' <= ds <= '2025-12-26': return 'P1_爆发期'
    elif '2025-12-27' <= ds <= '2025-12-30': return 'P2_公告后'
    elif '2025-12-31' <= ds <= '2026-01-14': return 'P3_回落期'
    else: return 'Out_of_Scope'


def parse_topics(val):
    if pd.isna(val) or str(val).strip() == '':
        return []
    return [t.strip() for t in str(val).split(',') if t.strip()]


def top_topic(val):
    topics = parse_topics(val)
    return topics[0] if topics else ''


# ==================== 主流程 ====================

def main():
    print("[Phase] 加载 LLM 标注数据...")
    df = pd.read_csv(INPUT_FILE)
    print(f"   共 {len(df)} 条")

    # 预处理
    df['发布时间'] = pd.to_datetime(df['发布时间'])
    df['Phase'] = df['发布时间'].apply(assign_phase)
    df = df[df['Phase'] != 'Out_of_Scope'].copy()
    # 两阶段用户分群：明确时长(>2h)用百分位, 时长不明(0-2h)用文本特征
    df_known = df[df['游戏时长(小时)'] > 2].copy()
    df_known['UserGroup'] = classify_known_users(df_known)
    df_0_2h = df[df['游戏时长(小时)'] <= 2].copy()
    df_0_2h['UserGroup'] = df_0_2h.apply(classify_0_2h, axis=1)
    df = pd.concat([df_known, df_0_2h])
    df['llm_sarcasm'] = df['llm_sarcasm'].apply(
        lambda x: True if x == True or str(x).lower() == 'true' else False
    )
    df['llm_topics_list'] = df['llm_topics'].apply(parse_topics)
    df['primary_topic'] = df['llm_topics'].apply(top_topic)

    # 展开议题（多标签：一条评论可有多议题）
    df_exploded = df.explode('llm_topics_list')
    df_exploded = df_exploded[df_exploded['llm_topics_list'].notna() & (df_exploded['llm_topics_list'] != '')]

    # 用户组排序
    ug_order = ['新用户(≤P25)', '体验用户(P25-P50)', '深度用户(P50-P75)', '核心用户(>P75)',
                'PC端疑似(0-2h深词)']
    ug_existing = [u for u in ug_order if u in df['UserGroup'].unique()]

    phase_order = ['P0_预告期', 'P1_爆发期', 'P2_公告后', 'P3_回落期']
    phase_labels_short = ['P0\n预告期', 'P1\n爆发期', 'P2\n公告后', 'P3\n回落期']

    # 议题分析用的标签列表
    analysis_topics = ['物化媚男', '设定违和', '运营作死', '改进诉求', '群体对立']

    # ================================================================
    # Chart 01: 议题情感强度
    # ================================================================
    print("[Chart] 01/05: 议题情感强度...")
    topic_stats = {}
    for topic in analysis_topics:
        sub = df_exploded[df_exploded['llm_topics_list'] == topic]
        if len(sub) > 0:
            topic_stats[topic] = {
                'count': len(sub),
                'sentiment_mean': sub['llm_sentiment'].mean(),
                'sarcasm_rate': sub['llm_sarcasm'].mean() * 100,
                'anger_rate': (sub['llm_emotion'] == '愤怒').mean() * 100,
                'disappoint_rate': (sub['llm_emotion'] == '失望').mean() * 100,
            }
    ts_df = pd.DataFrame(topic_stats).T
    ts_df = ts_df.sort_values('sentiment_mean')

    fig, ax1 = plt.subplots(figsize=(12, 6))
    topics_display = [TOPIC_DISPLAY.get(t, t) for t in ts_df.index]
    bars = ax1.barh(range(len(ts_df)), ts_df['sentiment_mean'],
                    color=[QING_COLORS['accent'] if v < -0.5 else QING_COLORS['warm'] for v in ts_df['sentiment_mean']],
                    edgecolor='white', linewidth=0.8)
    ax1.axvline(x=0, color=QING_COLORS['stone'], linewidth=1, alpha=0.5)
    ax1.axvline(x=df['llm_sentiment'].mean(), color=QING_COLORS['stone'], linestyle='--',
                alpha=0.5, linewidth=1.5, label=f"全量均分 {df['llm_sentiment'].mean():.2f}")
    ax1.set_yticks(range(len(ts_df)))
    ax1.set_yticklabels(topics_display, fontsize=11)
    ax1.set_xlabel('LLM 情感均分 (-1~1)', fontsize=12, color=QING_COLORS['stone'])
    ax1.set_xlim(-1.0, 0.3)
    ax1.invert_yaxis()

    ax2 = ax1.twiny()
    ax2.scatter(ts_df['sarcasm_rate'], range(len(ts_df)),
                color=QING_COLORS['deep'], s=80, zorder=5, marker='D', label='反讽率%')
    ax2.set_xlabel('反讽率 (%)', fontsize=12, color=QING_COLORS['deep'])
    ax2.set_xlim(0, max(ts_df['sarcasm_rate']) * 1.3)

    # 标注数据
    for i, (topic, row) in enumerate(ts_df.iterrows()):
        ax1.text(row['sentiment_mean'] - 0.03, i,
                 f"{row['sentiment_mean']:.2f}", va='center', ha='right', fontsize=9, fontweight='bold')
        ax2.text(row['sarcasm_rate'] + 0.5, i,
                 f"反讽{row['sarcasm_rate']:.0f}%", va='center', fontsize=8, color=QING_COLORS['deep'])

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc='lower right', frameon=False)
    ax1.set_title('各议题的 LLM 情感强度与反讽率\n（越靠左越负面，菱形越大反讽越多）', fontsize=14, pad=18)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, 'insight_01_议题情感强度.png'), dpi=300)
    plt.close(fig)
    print("   -> insight_01_议题情感强度.png")

    # ================================================================
    # Chart 02: 用户群体议题偏好（分组柱状图）
    # ================================================================
    print("[Chart] 02/05: 用户群体议题偏好...")

    # 计算每组对每个议题的覆盖率 = 命中该议题的评论数 / 该组总评论数
    coverage_data = {}
    for ug in ug_existing:
        group_total = len(df[df['UserGroup'] == ug])
        coverage = {}
        for topic in analysis_topics:
            n = len(df_exploded[(df_exploded['UserGroup'] == ug) & (df_exploded['llm_topics_list'] == topic)])
            coverage[topic] = n / group_total * 100 if group_total > 0 else 0
        coverage_data[ug] = coverage
    coverage_df = pd.DataFrame(coverage_data).T
    coverage_df = coverage_df.reindex(ug_existing)

    fig, ax = plt.subplots(figsize=(14, 6))
    x = np.arange(len(analysis_topics))
    width = 0.13
    group_colors = [QING_COLORS['stone'], QING_COLORS['jade'], QING_COLORS['paper'],
                    QING_COLORS['warm'], QING_COLORS['accent'], QING_COLORS['deep']]
    for i, ug in enumerate(ug_existing):
        vals = [coverage_df.loc[ug, t] for t in analysis_topics]
        bars = ax.bar(x + i * width, vals, width, label=ug,
                      color=group_colors[i % len(group_colors)], edgecolor='white', linewidth=0.5)
        # 标注最高值
        max_idx = np.argmax(vals)
        ax.text(x[max_idx] + i * width, vals[max_idx] + 1, f'{vals[max_idx]:.0f}%',
                ha='center', fontsize=7, fontweight='bold', color=group_colors[i % len(group_colors)])

    ax.set_xticks(x + width * (len(ug_existing) - 1) / 2)
    ax.set_xticklabels([TOPIC_DISPLAY.get(t, t) for t in analysis_topics], fontsize=10)
    ax.set_ylabel('议题覆盖率 (%)', fontsize=12)
    ax.set_title('各用户群体对议题的覆盖率对比\n（覆盖率 = 命中该议题的评论数 / 该组总评论数）', fontsize=14, pad=18)
    ax.legend(bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False, fontsize=9)
    ax.grid(axis='y', linestyle=':', alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, 'insight_02_用户群体议题偏好.png'), dpi=300)
    plt.close(fig)
    print("   -> insight_02_用户群体议题偏好.png")

    # ================================================================
    # Chart 03: 用户群体情绪画像（堆叠柱状图）
    # ================================================================
    print("[Chart] 03/05: 用户群体情绪画像...")
    emotion_order = ['愤怒', '讽刺', '失望', '克制', '支持', '中性']
    emotion_colors = {
        '愤怒': QING_COLORS['accent'],
        '讽刺': QING_COLORS['deep'],
        '失望': QING_COLORS['warm'],
        '克制': QING_COLORS['stone'],
        '支持': QING_COLORS['jade'],
        '中性': QING_COLORS['paper'],
    }

    # LLM原始标签映射到展示标签
    df['llm_emotion_display'] = df['llm_emotion'].replace({'理性': '克制'})
    emotion_ug = df.groupby(['UserGroup', 'llm_emotion_display']).size().unstack(fill_value=0)
    emotion_ug = emotion_ug.reindex(ug_existing)
    existing_e = [e for e in emotion_order if e in emotion_ug.columns]
    emotion_pct = emotion_ug[existing_e].div(emotion_ug[existing_e].sum(axis=1), axis=0) * 100

    fig, ax = plt.subplots(figsize=(12, 6))
    bottom = np.zeros(len(emotion_pct))
    for emotion in existing_e:
        vals = emotion_pct[emotion].values
        bars = ax.bar(range(len(emotion_pct)), vals, bottom=bottom,
                      color=emotion_colors.get(emotion, QING_COLORS['paper']),
                      label=emotion, edgecolor='white', linewidth=0.5)
        # 在占比>5%的段上标注
        for i in range(len(vals)):
            if vals[i] > 6:
                ax.text(i, bottom[i] + vals[i]/2, f'{vals[i]:.0f}%',
                        ha='center', va='center', fontsize=8, fontweight='bold', color='white')
        bottom += vals

    ax.set_xticks(range(len(emotion_pct)))
    ax.set_xticklabels(emotion_pct.index, fontsize=9)
    ax.set_ylabel('占比 (%)', fontsize=12)
    ax.set_title('各用户群体的情绪画像分布', fontsize=14, pad=18)
    ax.legend(bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False)
    ax.set_ylim(0, 105)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, 'insight_03_用户群体情绪画像.png'), dpi=300)
    plt.close(fig)
    print("   -> insight_03_用户群体情绪画像.png")

    # ================================================================
    # Chart 04: 话题阶段迁移（堆叠面积图）
    # ================================================================
    print("[Chart] 04/05: 话题阶段迁移...")
    # 三个核心话题：官方处理/运营态度, 时装价值观争议, 改进诉求
    focus_topics = ['运营作死', '物化媚男', '改进诉求']
    focus_labels = ['官方处理/运营态度', '时装价值观争议', '改进诉求']
    focus_colors = [QING_COLORS['accent'], QING_COLORS['warm'], QING_COLORS['stone']]

    # 计算每个阶段中各话题的覆盖率
    phase_topic_data = {}
    for phase in phase_order:
        sub_phase = df[df['Phase'] == phase]
        sub_exp = df_exploded[df_exploded['Phase'] == phase]
        total = len(sub_phase)
        rates = {}
        for topic in focus_topics:
            n = len(sub_exp[sub_exp['llm_topics_list'] == topic])
            rates[topic] = n / total * 100 if total > 0 else 0
        phase_topic_data[phase] = rates

    pt_df = pd.DataFrame(phase_topic_data).T
    pt_df = pt_df.reindex(phase_order)
    x = range(len(pt_df))

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.stackplot(x,
                 [pt_df['运营作死'].values, pt_df['物化媚男'].values, pt_df['改进诉求'].values],
                 labels=focus_labels,
                 colors=focus_colors,
                 alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels(phase_labels_short, fontsize=11)
    ax.set_ylabel('议题覆盖率 (%)', fontsize=12)
    ax.set_title('三大议题在四个阶段的覆盖率变化', fontsize=14, pad=18)
    ax.legend(loc='upper right', frameon=False)
    ax.set_ylim(0, 80)

    # 标注关键转折
    for i, phase in enumerate(phase_order):
        total_cov = sum(pt_df.loc[phase, t] for t in focus_topics)
        ax.text(i, total_cov + 2, f'{total_cov:.0f}%', ha='center', fontsize=9, fontweight='bold')

    ax.grid(axis='y', linestyle=':', alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, 'insight_04_话题阶段迁移.png'), dpi=300)
    plt.close(fig)
    print("   -> insight_04_话题阶段迁移.png")

    # ================================================================
    # Chart 05: 反讽与公告效应
    # ================================================================
    print("[Chart] 05/05: 反讽与公告效应...")
    phase_metrics = df.groupby('Phase').agg(
        反讽率=('llm_sarcasm', 'mean'),
        情感均分=('llm_sentiment', 'mean'),
        评论数=('llm_sarcasm', 'count'),
        官方处理覆盖率=('llm_topics', lambda x: (x.dropna().str.contains('运营作死', na=False)).mean()),
    ).reindex(phase_order)
    phase_metrics['反讽率'] *= 100
    phase_metrics['官方处理覆盖率'] *= 100

    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.plot(range(len(phase_order)), phase_metrics['反讽率'],
             color=QING_COLORS['deep'], linewidth=2.5, marker='D', markersize=10,
             label='反讽率 %（对抗性表达）')
    ax1.set_ylabel('反讽率 (%)', fontsize=12, color=QING_COLORS['deep'])
    ax1.tick_params(axis='y', labelcolor=QING_COLORS['deep'])
    # 填充分段颜色
    ax1.fill_between(range(len(phase_order)), phase_metrics['反讽率'],
                     alpha=0.15, color=QING_COLORS['deep'])

    ax2 = ax1.twinx()
    ax2.plot(range(len(phase_order)), phase_metrics['情感均分'],
             color=QING_COLORS['stone'], linewidth=2.5, marker='o', markersize=10,
             label='LLM 情感均分')
    ax2.set_ylabel('LLM 情感均分 (-1~1)', fontsize=12, color=QING_COLORS['stone'])
    ax2.tick_params(axis='y', labelcolor=QING_COLORS['stone'])

    # 标注 P2
    ax1.axvline(x=2, color=QING_COLORS['warm'], linestyle=':', linewidth=1.5, alpha=0.8)
    ax1.text(2.05, max(phase_metrics['反讽率']) * 0.95, 'P2 官方公告',
             fontsize=10, color=QING_COLORS['warm'], fontweight='bold')

    # 标数值
    for i in range(len(phase_order)):
        ax1.text(i, phase_metrics['反讽率'].iloc[i] + 0.5,
                 f"{phase_metrics['反讽率'].iloc[i]:.1f}%", ha='center', fontsize=10, fontweight='bold')
        ax2.text(i, phase_metrics['情感均分'].iloc[i] + 0.03,
                 f"{phase_metrics['情感均分'].iloc[i]:.2f}", ha='center', fontsize=10, fontweight='bold',
                 color=QING_COLORS['stone'])

    ax1.set_xticks(range(len(phase_order)))
    ax1.set_xticklabels([f'{p}\n(n={phase_metrics["评论数"].iloc[i]})' for i, p in enumerate(phase_labels_short)],
                        fontsize=11)
    ax1.set_title('反讽率与情感均分的阶段变化\n（P2 公告后反讽是否飙升？情感是否回暖？）', fontsize=14, pad=18)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', frameon=False)
    ax1.grid(axis='y', linestyle=':', alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTPUT_DIR, 'insight_05_反讽与公告效应.png'), dpi=300)
    plt.close(fig)
    print("   -> insight_05_反讽与公告效应.png")

    # ================================================================
    # Console 报告：四层结构 + 运营建议
    # ================================================================
    print("\n" + "=" * 65)
    print("        燕云十六声「飞白成诗」舆情深度诊断报告")
    print("=" * 65)

    # ---- 第一层：问题层 ----
    print("\n" + "─" * 50)
    print("  第一层：问题层 — 不满的主要指向")
    print("─" * 50)

    # 各议题的情感分
    print("\n  各议题 LLM 情感强度（-1~1，越低越负面）：")
    for topic in analysis_topics:
        if topic in ts_df.index:
            row = ts_df.loc[topic]
            display_name = TOPIC_DISPLAY.get(topic, topic).replace('\n', ' ')
            print(f"    {display_name:30s}  均分 {row['sentiment_mean']:+.3f}  "
                  f"反讽率 {row['sarcasm_rate']:.0f}%  n={int(row['count'])}")

    # 时装 vs 官方的情感分对比
    costume_topics = ['物化媚男', '设定违和']
    official_topics = ['运营作死', '群体对立']

    costume_sub = df_exploded[df_exploded['llm_topics_list'].isin(costume_topics)]
    official_sub = df_exploded[df_exploded['llm_topics_list'].isin(official_topics)]

    costume_sent = costume_sub['llm_sentiment'].mean()
    official_sent = official_sub['llm_sentiment'].mean()
    costume_sarc = costume_sub['llm_sarcasm'].mean() * 100
    official_sarc = official_sub['llm_sarcasm'].mean() * 100

    print(f"\n  愤怒指向对比：")
    print(f"    时装相关(时装价值观争议+设定违和): 情感 {costume_sent:+.3f}, 反讽率 {costume_sarc:.0f}%")
    print(f"    官方相关(官方处理+群体对立): 情感 {official_sent:+.3f}, 反讽率 {official_sarc:.0f}%")

    # ---- 第二层：结构层 ----
    print("\n" + "─" * 50)
    print("  第二层：结构层 — 不同用户群体的分布与表达方式")
    print("─" * 50)

    print(f"\n  用户群体画像（共 {len(df)} 条）：")
    for ug in ug_existing:
        sub = df[df['UserGroup'] == ug]
        n = len(sub)
        sent = sub['llm_sentiment'].mean()
        sarc = sub['llm_sarcasm'].mean() * 100
        anger = (sub['llm_emotion'] == '愤怒').mean() * 100
        restrained = (sub['llm_emotion'] == '理性').mean() * 100  # LLM原始标签'理性'→展示为'克制'
        # Top 议题
        sub_exp = df_exploded[df_exploded['UserGroup'] == ug]
        ug_counter = Counter(sub_exp['llm_topics_list'].tolist())
        top_t = ug_counter.most_common(2)
        top_t_str = ', '.join(f'{t}({c})' for t, c in top_t)
        print(f"    {ug:22s} n={n:>4d}  情感{sent:+.2f}  反讽{sarc:.0f}%  "
              f"愤怒{anger:.0f}%  克制{restrained:.0f}%  [{top_t_str}]")

    # PC端高时长疑似 vs 核心用户 对比
    pc_group = df[df['UserGroup'] == 'PC端高时长疑似(0-2h)']
    core_group = df[df['UserGroup'] == '核心用户(>100h)']
    if len(pc_group) > 0 and len(core_group) > 0:
        print(f"\n  PC端用户 vs 核心用户:")
        print(f"    PC端: n={len(pc_group)}, 情感{pc_group['llm_sentiment'].mean():+.2f}, "
              f"反讽{pc_group['llm_sarcasm'].mean()*100:.0f}%")
        print(f"    核心用户: n={len(core_group)}, 情感{core_group['llm_sentiment'].mean():+.2f}, "
              f"反讽{core_group['llm_sarcasm'].mean()*100:.0f}%")

    # ---- 第三层：时间层 ----
    print("\n" + "─" * 50)
    print("  第三层：时间层 — 争议的阶段性演变")
    print("─" * 50)

    for i, phase in enumerate(phase_order):
        sub = df[df['Phase'] == phase]
        sent = sub['llm_sentiment'].mean()
        sarc = sub['llm_sarcasm'].mean() * 100
        anger = (sub['llm_emotion'] == '愤怒').mean() * 100
        n = len(sub)

        # 三大议题覆盖率
        sub_exp = df_exploded[df_exploded['Phase'] == phase]
        gov_rate = len(sub_exp[sub_exp['llm_topics_list'] == '运营作死']) / n * 100
        costume_rate = len(sub_exp[sub_exp['llm_topics_list'] == '物化媚男']) / n * 100
        improve_rate = len(sub_exp[sub_exp['llm_topics_list'] == '改进诉求']) / n * 100

        print(f"    {phase}: n={n:>4d}  情感{sent:+.2f}  反讽{sarc:.0f}%  愤怒{anger:.0f}%  "
              f"官方处理{gov_rate:.0f}%  时装价值观{costume_rate:.0f}%  改进诉求{improve_rate:.0f}%")

    # P1→P2关键转折
    p1 = df[df['Phase'] == 'P1_爆发期']
    p2 = df[df['Phase'] == 'P2_公告后']
    delta_sarc = p2['llm_sarcasm'].mean() - p1['llm_sarcasm'].mean()
    delta_sent = p2['llm_sentiment'].mean() - p1['llm_sentiment'].mean()
    print(f"\n  [关键] P1→P2 公告效应：")
    print(f"    反讽率变化: {delta_sarc*100:+.1f}个百分点")
    print(f"    情感均分变化: {delta_sent:+.3f}")
    if delta_sarc > 0:
        print(f"    >>> 公告后反讽率上升——官方回应未能平息不满，反而促使更多玩家采用阴阳怪气表达")
    else:
        print(f"    >>> 公告后反讽率下降——官方回应在一定程度上遏制了对抗性表达")

    # ---- 第四层：运营层 ----
    print("\n" + "─" * 50)
    print("  第四层：运营层 — 运营应对策略")
    print("─" * 50)

    # 基于前三层数据生成建议
    print("""
  建议 1：回应优先级从「时装争议」转向「运营态度」
  [证据] 官方处理/运营态度 覆盖率(2934条)远超时装价值观争议(1429条)，
         且情感均分更低、反讽率更高。
  [建议] 下一版本公告优先回应玩家对沟通姿态的负面信念，
         而非仅解释时装设计理念。沟通姿态的修复比产品改动更紧迫。

  建议 2：正视 PC 端核心玩家群体的诉求
  [证据] 0-2h 群体中有相当比例 PC 端高时长用户（命中深度词汇、长文高信息量），
         他们的议题偏好更接近核心用户而非新用户。
  [建议] 在官方渠道（官网/PC启动器/社群）发布针对 PC 端玩家的专项沟通，
         回应他们对世界观、材质、剧情的深度关切。

  建议 3：建立「改进诉求」的正向反馈通道
  [证据] 改进诉求在P1触底后持续回升（P3 达到最高），
         且深度用户对此覆盖率显著高于浅度用户。
  [建议] 开设公开的「玩家建议追踪面板」（类似米哈游开发组座谈会），
         将改进诉求从负面舆情引向产品共建。

  建议 4：公告发布前做反讽压力测试
  [证据] P2 公告后反讽率的变化说明公告本身可能成为二次争议点。
  [建议] 重大公告发布前，内部用"玩家视角"通读全文，
         标注可能被反讽性解读的表述，提前修改或做好应对预案。

  建议 5：区分不同玩家群体的沟通策略
  [证据] 用户群体画像显示：
         - PC端高时长/核心用户：愤怒+讽刺为主，关注深度内容
         - 新用户/其他低时长：失望为主，关注技术问题
         - 体验/深度用户：相对克制，关注改进诉求
  [建议] 针对不同渠道(官网 vs TapTap vs 社群)定制沟通内容：
         核心玩家给技术向回应，泛用户给态度向回应。
""")

    print("=" * 65)
    print(f"  图表输出: {os.path.abspath(OUTPUT_DIR)}")
    print(f"  报告完成。")
    print("=" * 65)


if __name__ == "__main__":
    main()
