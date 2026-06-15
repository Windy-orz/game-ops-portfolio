# 游戏运营数据分析作品集

> 三个独立项目，分别展示舆情分析、产品拆解、工程自动化能力。
> 面向岗位：游戏运营 / 数据运营（2027 届实习）

---

## 项目概览

| 项目 | 一句话 | 核心产出 |
|------|------|------|
| **[项目一：燕云十六声运营数据分析](project_01_yanyun/)** | LLM + PostgreSQL + 跨平台对比 | 三模块代码 + 图表 + 报告 + PPT |
| **[项目二：无期迷途运营设计拆解](project_02_wuqi/)** | 资源循环到商业化路径的系统拆解 | 6页拆解PDF |
| **[项目三：行业资讯自动化管道](project_03_news/)** | 44个信息源的LLM驱动每日资讯 | 核心源码 + NPC配置 |

---

## 目录结构

```
game-ops-portfolio/
├── README.md
│
├── project_01_yanyun/                    # 燕云十六声运营数据分析
│   ├── 作品集_燕云十六声.pptx            # 10 页 PPT 作品集
│   ├── module_a_taptap/                  # TapTap 舆情分析（爬虫/LLM标注/分析/Kappa验证）
│   │   ├── scripts/                      # 5 个 Python 脚本
│   │   ├── charts/                       # 关键图表
│   │   ├── data/                         # 200 条脱敏样本
│   │   └── report/                       # 汇报文档
│   ├── module_b_comparison/              # 跨平台对比
│   │   ├── sql/                          # PERCENTILE_CONT + LAG 核心 SQL
│   │   ├── scripts/                      # 数据提取 + 对比分析
│   │   ├── charts/                       # 对比图表
│   │   └── report/                       # 对比分析报告
│   └── module_c_steam_sql/               # Steam 运营数据库
│       ├── sql/                          # DDL + 留存/Cohort + RFM
│       ├── scripts/                      # 采集/导入/合成/分析共 7 个脚本
│       └── report/                       # 分析报告
│
├── project_02_wuqi/                      # 无期迷途运营设计拆解
│   └── 无期迷途拆解.pdf                  # 6 页拆解 PPT
│
└── project_03_news/                      # 行业资讯自动化管道
    ├── scripts/                          # 核心管道脚本（daily + pipeline + prompts）
    └── config/                           # 信息源配置 + NPC 编辑角色设定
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

## 数据说明

- **项目一 TapTap 评论数据**：100% 真实。repo 中提供 200 条脱敏样本，完整数据因隐私原因未公开
- **项目一 Steam 评论数据**：100% 真实，全窗口分层随机抽样（V1.0-V1.7）。采集脚本：`fetch_reviews_v2.py`，抽样脚本：`sample_reviews.py`
- **项目一 行为/付费数据**：基于行业参数模拟生成，仅用于展示 SQL 分析方法论
- **所有 API 密钥与数据库密码**：已通过 .gitignore 排除

---

> 更新日期：2026-06-15 · 中山大学 城乡规划学 硕士在读（2027 届）
