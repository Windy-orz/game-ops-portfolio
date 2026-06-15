"""
LLM标注可靠性验证 — Cohen's Kappa 计算
==========================================
用法:
  Step 1 (生成标注模板):
    python scripts/kappa_validation.py --generate

  Step 2 (用户完成手工标注后，计算Kappa):
    python scripts/kappa_validation.py --calculate

四维度标注标准:
  - sentiment: 情感分数 (-1.0 到 1.0，连续值)
  - sarcasm:   反讽判断 (True/False)
  - topics:    议题标签 (多选: 时装价值观争议,群体对立,设定违和,官方处理/运营态度,改进诉求,其他)
              注: LLM原始标签"物化媚男"已中性化映射为"时装价值观争议"，Kappa计算自动对齐
  - emotion:   情绪类别 (单选: 愤怒,讽刺,失望,理性,支持,其他)
"""

import pandas as pd
import numpy as np
import os, sys, re, argparse
from sklearn.metrics import cohen_kappa_score
from datetime import datetime

# 修复 Windows GBK 编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 路径配置
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
REPORT_DIR = os.path.join(BASE_DIR, "report")
INPUT_FILE = os.path.join(DATA_DIR, "sentiment_full_llm.csv")
TEMPLATE_FILE = os.path.join(DATA_DIR, "manual_annotation_template.csv")
ANNOTATED_FILE = os.path.join(DATA_DIR, "manual_annotation_completed.csv")
REPORT_FILE = os.path.join(REPORT_DIR, "kappa_validation_report.md")

# 议题标签全集（中性化表述）
# 与 LLM 原始标签的映射关系（Kappa 计算时自动对齐）
ALL_TOPICS = ["时装价值观争议", "群体对立", "设定违和", "官方处理/运营态度", "改进诉求", "其他"]
TOPIC_LABEL_MAP = {
    "时装价值观争议": "物化媚男",   # 手工标注 → LLM原始标签
    "物化媚男": "时装价值观争议",    # LLM原始标签 → 手工标注
}
# 情绪类别全集
ALL_EMOTIONS = ["愤怒", "讽刺", "失望", "理性", "支持", "其他"]


def generate_template(n_samples=100, random_state=42):
    """Step 1: 随机抽样 + 生成手工标注模板CSV"""
    print(f"读取全量数据: {INPUT_FILE}")
    df = pd.read_csv(INPUT_FILE)
    print(f"  总评论数: {len(df)}")

    # 随机抽样
    sample = df.sample(n=n_samples, random_state=random_state).copy()
    sample = sample.reset_index(drop=True)

    # 构建模板列
    template = pd.DataFrame()
    template["sample_id"] = range(1, n_samples + 1)
    template["发布时间"] = sample["发布时间"]
    template["昵称"] = sample["昵称"]
    template["评分"] = sample["评分"]
    template["游戏时长_小时"] = sample["游戏时长(小时)"]
    template["内容"] = sample["内容"]

    # LLM 原始标注（供对比参考，标注时请勿查看以保持独立性）
    template["llm_sentiment"] = sample["llm_sentiment"]
    template["llm_sarcasm"] = sample["llm_sarcasm"]
    template["llm_topics"] = sample["llm_topics"]
    template["llm_emotion"] = sample["llm_emotion"]

    # 空白手工标注列
    template["manual_sentiment"] = ""       # 填写 -1.0 到 1.0
    template["manual_sarcasm"] = ""         # 填写 True 或 False
    template["manual_topics"] = ""          # 填写议题，多选用逗号分隔
    template["manual_emotion"] = ""         # 填写情绪，单选
    template["标注备注"] = ""               # 可选：标注时的疑问或备注

    # 标注说明行（作为第二行插入，CSV打开时可见）
    os.makedirs(DATA_DIR, exist_ok=True)
    template.to_csv(TEMPLATE_FILE, index=False, encoding="utf-8-sig")

    print(f"\n✅ 标注模板已生成: {TEMPLATE_FILE}")
    print(f"   抽样数: {n_samples}")
    print(f"   随机种子: {random_state}")
    print(f"\n📋 标注说明:")
    print(f"   manual_sentiment: 情感分数，范围 -1.0(强烈负面) 到 1.0(强烈正面)，0=中性")
    print(f"   manual_sarcasm:   反讽判断，True=该评论使用了反讽/阴阳怪气，False=正常表达")
    print(f"   manual_topics:    议题标签，多选用逗号分隔")
    print(f"       可选: {', '.join(ALL_TOPICS)}")
    print(f"   manual_emotion:   情绪类别，单选")
    print(f"       可选: {', '.join(ALL_EMOTIONS)}")
    print(f"\n⚠️  标注时请勿查看 llm_* 列，以保持标注独立性。")
    print(f"   完成标注后保存为: {ANNOTATED_FILE}")
    print(f"   然后运行: python scripts/kappa_validation.py --calculate")


def sentiment_to_category(score):
    """将连续情感分数转换为5档分类（用于Weighted Kappa）"""
    if score <= -0.6:
        return "强烈负面"
    elif score <= -0.2:
        return "负面"
    elif score < 0.2:
        return "中性"
    elif score < 0.6:
        return "正面"
    else:
        return "强烈正面"


def parse_topics_set(topics_str):
    """解析议题字符串为集合"""
    if pd.isna(topics_str) or str(topics_str).strip() == "":
        return set()
    return set(t.strip() for t in str(topics_str).split(",") if t.strip())


def jaccard_similarity(set1, set2):
    """计算两个集合的Jaccard相似度"""
    if not set1 and not set2:
        return 1.0
    if not set1 or not set2:
        return 0.0
    return len(set1 & set2) / len(set1 | set2)


def calculate_kappa():
    """Step 2: 读取手工标注结果 + 计算Cohen's Kappa"""
    if not os.path.exists(ANNOTATED_FILE):
        print(f"❌ 未找到手工标注文件: {ANNOTATED_FILE}")
        print(f"   请先将标注模板 {TEMPLATE_FILE} 完成标注后保存为此文件名")
        sys.exit(1)

    print(f"读取手工标注数据: {ANNOTATED_FILE}")
    df = pd.read_csv(ANNOTATED_FILE)

    # 过滤掉未标注的行
    valid = df[df["manual_sentiment"].notna() & (df["manual_sentiment"] != "")].copy()
    if len(valid) == 0:
        print("❌ 未检测到任何手工标注数据，请检查CSV文件")
        sys.exit(1)

    n_total = len(df)
    n_valid = len(valid)
    print(f"   总抽样数: {n_total}")
    print(f"   已完成标注: {n_valid}")
    if n_valid < n_total:
        print(f"   ⚠️  有 {n_total - n_valid} 条未完成标注，将仅对已标注条目计算Kappa")

    # ---- 1. 情感分数: Weighted Cohen's Kappa (5档) ----
    valid["llm_sent_cat"] = valid["llm_sentiment"].apply(sentiment_to_category)
    valid["manual_sent_cat"] = pd.to_numeric(valid["manual_sentiment"], errors="coerce").apply(sentiment_to_category)

    sent_cats = ["强烈负面", "负面", "中性", "正面", "强烈正面"]
    valid_sent = valid[valid["manual_sent_cat"].notna() & valid["llm_sent_cat"].notna()]

    if len(valid_sent) > 1:
        sentiment_kappa = cohen_kappa_score(
            valid_sent["llm_sent_cat"], valid_sent["manual_sent_cat"],
            labels=sent_cats
        )
        # 也计算连续值的Pearson相关系数
        valid_sent["manual_sent_val"] = pd.to_numeric(valid_sent["manual_sentiment"], errors="coerce")
        sentiment_pearson = valid_sent["llm_sentiment"].corr(valid_sent["manual_sent_val"])
    else:
        sentiment_kappa = None
        sentiment_pearson = None

    # ---- 2. 反讽判断: Cohen's Kappa (二分类) ----
    valid["manual_sarcasm_bool"] = valid["manual_sarcasm"].apply(
        lambda x: True if str(x).strip().lower() in ["true", "1", "yes", "是", "y"] else (
            False if str(x).strip().lower() in ["false", "0", "no", "否", "n", ""] else None
        )
    )
    valid["llm_sarcasm_bool"] = valid["llm_sarcasm"].apply(
        lambda x: True if str(x).strip().lower() == "true" else False
    )
    valid_sarcasm = valid[valid["manual_sarcasm_bool"].notna()]
    if len(valid_sarcasm) > 1:
        sarcasm_kappa = cohen_kappa_score(
            valid_sarcasm["llm_sarcasm_bool"], valid_sarcasm["manual_sarcasm_bool"]
        )
        # 计算一致率
        sarcasm_agreement = (valid_sarcasm["llm_sarcasm_bool"] == valid_sarcasm["manual_sarcasm_bool"]).mean()
    else:
        sarcasm_kappa = None
        sarcasm_agreement = None

    # ---- 3. 议题标签: 每个议题的Cohen's Kappa + 整体Jaccard ----
    # 将 LLM 原始标签映射到中性化标签，确保与手工标注可比
    def normalize_topics(topics_set):
        """将 LLM 的"物化媚男"映射为中性化标签"时装价值观争议" """
        normalized = set()
        for t in topics_set:
            normalized.add(TOPIC_LABEL_MAP.get(t, t))
        return normalized

    topic_kappas = {}
    valid_topic_rows = []
    for idx, row in valid.iterrows():
        llm_set = normalize_topics(parse_topics_set(row["llm_topics"]))
        manual_set = normalize_topics(parse_topics_set(row["manual_topics"]))
        if len(manual_set) > 0 or len(llm_set) > 0:
            valid_topic_rows.append((llm_set, manual_set))

    if valid_topic_rows:
        jaccard_scores = [jaccard_similarity(llm, man) for llm, man in valid_topic_rows]
        avg_jaccard = np.mean(jaccard_scores)
        median_jaccard = np.median(jaccard_scores)

        # 每个议题的Kappa
        for topic in ALL_TOPICS:
            llm_has = []
            manual_has = []
            for llm_set, manual_set in valid_topic_rows:
                llm_has.append(topic in llm_set)
                manual_has.append(topic in manual_set)
            if len(set(llm_has)) > 1 or len(set(manual_has)) > 1:
                try:
                    k = cohen_kappa_score(llm_has, manual_has)
                    topic_kappas[topic] = k
                except ValueError:
                    topic_kappas[topic] = None
            else:
                # 全为同一标签时Kappa未定义
                topic_kappas[topic] = None if len(set(llm_has)) <= 1 and len(set(manual_has)) <= 1 else 0.0

        # 完美一致率（议题完全匹配的比例）
        exact_match = sum(1 for llm, man in valid_topic_rows if llm == man) / len(valid_topic_rows)
    else:
        avg_jaccard = None
        median_jaccard = None
        exact_match = None

    # ---- 4. 情绪类别: Cohen's Kappa (多分类) ----
    valid_emotion = valid[
        valid["manual_emotion"].notna() & (valid["manual_emotion"].str.strip() != "")
    ].copy()
    valid_emotion["manual_emotion_clean"] = valid_emotion["manual_emotion"].str.strip()
    valid_emotion["llm_emotion_clean"] = valid_emotion["llm_emotion"].str.strip()

    if len(valid_emotion) > 1:
        emotion_kappa = cohen_kappa_score(
            valid_emotion["llm_emotion_clean"], valid_emotion["manual_emotion_clean"]
        )
        emotion_agreement = (valid_emotion["llm_emotion_clean"] == valid_emotion["manual_emotion_clean"]).mean()
    else:
        emotion_kappa = None
        emotion_agreement = None

    # ---- 生成报告 ----
    os.makedirs(REPORT_DIR, exist_ok=True)

    report_lines = []
    report_lines.append("# LLM标注可靠性验证报告（Cohen's Kappa）")
    report_lines.append("")
    report_lines.append(f"> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    report_lines.append(f"> 抽样方法: 随机抽样 {n_total} 条（random_state=42）")
    report_lines.append(f"> 有效标注: {n_valid} 条（{n_valid/n_total*100:.1f}%）")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    report_lines.append("## 一、Kappa 值汇总")
    report_lines.append("")
    report_lines.append("| 维度 | 指标 | 数值 | 解读 |")
    report_lines.append("|------|------|------|------|")
    report_lines.append(f"| 情感分数 | Weighted Kappa (5档) | {sentiment_kappa:.3f} | {_interpret_kappa(sentiment_kappa)} |")
    report_lines.append(f"| 情感分数 | Pearson r (连续) | {sentiment_pearson:.3f} | {_interpret_pearson(sentiment_pearson) if sentiment_pearson else 'N/A'} |")
    report_lines.append(f"| 反讽判断 | Cohen's Kappa (二分类) | {sarcasm_kappa:.3f} | {_interpret_kappa(sarcasm_kappa)} |")
    report_lines.append(f"| 反讽判断 | 一致率 | {sarcasm_agreement:.1%} | — |")
    report_lines.append(f"| 情绪类别 | Cohen's Kappa (多分类) | {emotion_kappa:.3f} | {_interpret_kappa(emotion_kappa)} |")
    report_lines.append(f"| 情绪类别 | 一致率 | {emotion_agreement:.1%} | — |")
    report_lines.append(f"| 议题标签 | 平均Jaccard相似度 | {avg_jaccard:.3f} | — |")
    report_lines.append(f"| 议题标签 | 中位Jaccard相似度 | {median_jaccard:.3f} | — |")
    report_lines.append(f"| 议题标签 | 完全一致率 | {exact_match:.1%} | — |")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    report_lines.append("## 二、各议题 Cohen's Kappa")
    report_lines.append("")
    report_lines.append("| 议题 | Kappa | 解读 |")
    report_lines.append("|------|-------|------|")
    for topic in ALL_TOPICS:
        k = topic_kappas.get(topic)
        k_str = f"{k:.3f}" if k is not None else "N/A"
        interp = _interpret_kappa(k) if k is not None else "样本不足"
        report_lines.append(f"| {topic} | {k_str} | {interp} |")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    report_lines.append("## 三、分歧样本分析")
    report_lines.append("")
    report_lines.append(f"### 3.1 反讽判断分歧 ({len(valid_sarcasm) - int(sarcasm_agreement * len(valid_sarcasm)) if sarcasm_agreement else '?'} 条)")
    report_lines.append("")
    if sarcasm_agreement:
        disagree = valid_sarcasm[valid_sarcasm["llm_sarcasm_bool"] != valid_sarcasm["manual_sarcasm_bool"]]
        if len(disagree) > 0:
            report_lines.append("| # | 评论摘要 | LLM判定 | 人工判定 | 分歧分析 |")
            report_lines.append("|---|---------|---------|---------|---------|")
            for i, (_, row) in enumerate(disagree.head(10).iterrows()):
                text = str(row["内容"]).replace("<br>", " ")[:60]
                llm_s = "反讽" if row["llm_sarcasm_bool"] else "正常"
                man_s = "反讽" if row["manual_sarcasm_bool"] else "正常"
                report_lines.append(f"| {i+1} | {text}... | {llm_s} | {man_s} | |")
        else:
            report_lines.append("> 无反讽判断分歧。")
    report_lines.append("")
    report_lines.append(f"### 3.2 情绪类别分歧")
    report_lines.append("")
    if emotion_agreement:
        disagree_emo = valid_emotion[valid_emotion["llm_emotion_clean"] != valid_emotion["manual_emotion_clean"]]
        if len(disagree_emo) > 0:
            report_lines.append("| # | 评论摘要 | LLM情绪 | 人工情绪 |")
            report_lines.append("|---|---------|---------|---------|")
            for i, (_, row) in enumerate(disagree_emo.head(10).iterrows()):
                text = str(row["内容"]).replace("<br>", " ")[:60]
                report_lines.append(f"| {i+1} | {text}... | {row['llm_emotion_clean']} | {row['manual_emotion_clean']} |")
        else:
            report_lines.append("> 无情绪类别分歧。")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    report_lines.append("## 四、方法可靠性结论")
    report_lines.append("")
    report_lines.append("| Kappa 范围 | 一致性水平 |")
    report_lines.append("|-----------|----------|")
    report_lines.append("| < 0.00 | Poor（差） |")
    report_lines.append("| 0.00 – 0.20 | Slight（轻微） |")
    report_lines.append("| 0.21 – 0.40 | Fair（一般） |")
    report_lines.append("| 0.41 – 0.60 | Moderate（中等） |")
    report_lines.append("| 0.61 – 0.80 | Substantial（较好） |")
    report_lines.append("| 0.81 – 1.00 | Almost Perfect（几乎完美） |")
    report_lines.append("")
    report_lines.append(f"**总体评估**: ")
    report_lines.append(f"- 情感分数维度: {_interpret_kappa(sentiment_kappa)}")
    report_lines.append(f"- 反讽判断维度: {_interpret_kappa(sarcasm_kappa)}")
    report_lines.append(f"- 情绪类别维度: {_interpret_kappa(emotion_kappa)}")
    report_lines.append(f"- 议题标签维度: Jaccard = {avg_jaccard:.3f}（{_interpret_jaccard(avg_jaccard)}）")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    report_lines.append("## 五、后续改进")
    report_lines.append("")
    report_lines.append("1. 如果Kappa < 0.6，建议增加标注者间的校准讨论")
    report_lines.append("2. 对于分歧较大的议题标签，考虑细化标注指南中的定义边界")
    report_lines.append("3. 可增加第二位标注者进行Inter-rater reliability验证")

    report = "\n".join(report_lines)

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(report)

    print(report)
    print(f"\n✅ 报告已保存: {REPORT_FILE}")


def _interpret_kappa(kappa):
    """解读Kappa值"""
    if kappa is None:
        return "N/A"
    if kappa < 0.00:
        return "Poor（差）— 低于随机水平"
    elif kappa < 0.21:
        return "Slight（轻微一致）"
    elif kappa < 0.41:
        return "Fair（一般一致）"
    elif kappa < 0.61:
        return "Moderate（中等一致）"
    elif kappa < 0.81:
        return "Substantial（较好一致）✅"
    else:
        return "Almost Perfect（几乎完美）✅✅"


def _interpret_pearson(r):
    """解读Pearson相关系数"""
    if r is None:
        return "N/A"
    if r > 0.9:
        return "Excellent"
    elif r > 0.8:
        return "Very Good"
    elif r > 0.7:
        return "Good"
    elif r > 0.6:
        return "Moderate"
    else:
        return "Low"


def _interpret_jaccard(j):
    """解读Jaccard相似度"""
    if j is None:
        return "N/A"
    if j > 0.8:
        return "Excellent（高度一致）"
    elif j > 0.6:
        return "Good（较好一致）"
    elif j > 0.4:
        return "Moderate（中等一致）"
    else:
        return "Low（低一致，需检查标注标准）"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LLM标注可靠性验证 — Cohen's Kappa")
    parser.add_argument("--generate", action="store_true", help="生成手工标注模板CSV（Step 1）")
    parser.add_argument("--calculate", action="store_true", help="计算Cohen's Kappa（Step 2，需先完成手工标注）")
    args = parser.parse_args()

    if args.calculate:
        calculate_kappa()
    else:
        # 默认执行生成模板
        generate_template()
