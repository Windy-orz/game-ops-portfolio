# 游戏运营数据分析作品集

> **同一款游戏，三种数据视角：LLM 解剖舆情危机，SQL 追踪版本健康，跨平台对比发现认知断层。**
>
> 面向岗位：游戏运营 / 数据运营（2027 届实习）

---

## 项目概览

| 模块 | 数据源 | 核心技术 | 核心发现 |
|------|------|------|------|
| **[A — TapTap 舆情分析](module_a_taptap/)** | 4,756 条评论 | DeepSeek API 四维标注 + Cohen's Kappa | 争议从产品升级到信任（2:1），反讽率 35.4% |
| **[B — 跨平台对比](module_b_comparison/)** | TapTap + Steam V1.1 | PostgreSQL + Python 对齐 | 同版本好评率差距 76pp，争议未外溢 |
| **[C — Steam SQL 分析](module_c_steam_sql/)** | 10,731 条评论 + 合成数据 | PostgreSQL 星型模型 + 10 条 SQL | V1.7 中文反弹 +42.6pp，内容是口碑核心驱动 |

**目录结构：**

```
game-ops-portfolio/
├── README.md                           # 本文件
├── 项目论文_燕云十六声.md               # 完整论文（8章 + 附录）
├── 项目论文_无期迷途拆解.md             # 完整论文（6章）
├── 项目论文_行业资讯自动化管道.md        # 完整论文（6章）
├── 作品集_燕云十六声_v8.pptx            # 10 页 PPT 作品集
│
├── module_a_taptap/                    # 模块 A：TapTap 舆情危机分析
│   ├── scripts/                        # 爬虫 + LLM标注 + 分析 + Kappa验证
│   ├── data/                           # 200 条脱敏样本数据
│   ├── charts/                         # 关键图表
│   └── report/                         # 汇报文档
│
├── module_b_comparison/                # 模块 B：跨平台对比分析
│   ├── scripts/                        # 数据提取 + 对比分析
│   ├── sql/                            # 跨平台对比 SQL（PERCENTILE_CONT + LAG）
│   ├── charts/                         # 对比图表
│   └── report/                         # 对比分析报告
│
└── module_c_steam_sql/                 # 模块 C：Steam 运营数据库
    ├── scripts/                        # Steam 采集 + 导入 + 合成 + 分析
    ├── sql/                            # DDL + 10 条核心 SQL
    ├── data/                           # Steam 评论样本
    └── report/                         # 分析报告
```

---

## 技术栈

| 类别 | 具体技术 |
|------|------|
| **数据分析** | Python（pandas / matplotlib / seaborn / scikit-learn） |
| **SQL / 数据库** | PostgreSQL 16（窗口函数 / Cohort / RFM / EXPLAIN ANALYZE） |
| **LLM 应用** | DeepSeek API（大规模文本标注 + 自动化摘要）· Cohen's Kappa 标注验证 |
| **自动化** | Node.js / TypeScript · GitHub Actions |
| **可视化** | matplotlib · seaborn · HTML/CSS 内联 |

---

## 面试叙述线（1 分钟版）

> "我用燕云十六声做了三个维度的运营数据分析。
>
> 第一，用 DeepSeek API 对 TapTap 4,756 条评论做了全量四维度标注（情感/反讽/议题/情绪），量化了一场舆情危机。发现玩家愤怒的真正指向不是时装设计，而是官方处理与沟通方式——覆盖率 2:1。反讽率 35.4%，传统 NLP 工具对此分歧率 56.7%。手工标注 100 条验证了 LLM 方向可靠（Pearson r=0.826）。
>
> 第二，用 PostgreSQL 建了星型模型运营数据库，写了 10 条 SQL（LAG / NTILE / PERCENTILE_CONT / Cohort / RFM），追踪 8 个版本的评价趋势。发现 V1.7 皇宫版本将中文好评率从 50% 拉回 92.6%，单版反弹 42.6pp，中文玩家波动幅度是英文的 3 倍。
>
> 第三，做了跨平台对比——同一 V1.1 版本，TapTap 正面率 11%，Steam 87%，差距 76pp。飞白成诗是国服特有的文化本地化事件，未外溢至 Steam。"

---

## 数据说明

- **TapTap 评论数据**：100% 真实，通过 DrissionPage 爬虫采集。repo 中提供 200 条脱敏样本（已移除用户名），完整数据因隐私原因未公开
- **Steam 评论数据**：100% 真实，通过 Steam 公开 API 全窗口采集（V1.0-V1.7，每版本覆盖完整窗口），在版本内部进行分层随机抽样（按语言分层、保持正负比例）。采集脚本：`module_c_steam_sql/scripts/fetch_reviews_v2.py`，抽样脚本：`sample_reviews.py`
- **行为/付费数据**：基于行业参数模拟生成（对数正态 + 帕累托分布），仅用于展示 SQL 分析方法论
- **所有 API 密钥与数据库密码**：已通过 .gitignore 排除

---

> 更新日期：2026-06-15 · 中山大学 城乡规划学 硕士在读（2027 届）
