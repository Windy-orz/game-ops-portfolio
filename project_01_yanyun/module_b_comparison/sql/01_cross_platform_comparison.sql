-- ============================================================
-- 模块 B — 跨平台对比核心 SQL
-- ============================================================
-- 用途: 比较 TapTap 中文 vs Steam 中英文在 V1.1 窗口的评价差异
-- 注意: TapTap 数据在 CSV 中（不在 PostgreSQL），
--       本文件为 Steam 侧查询 + 对比逻辑文档
-- 面试语法点: PERCENTILE_CONT, LAG 窗口函数, CTE, 条件聚合
-- ============================================================

-- -------------------------------------------------------
-- B-SQL-1: V1.1 期间语言组好评率对比（含 PERCENTILE_CONT）
-- -------------------------------------------------------
-- 分析V1.1事件期间，中文Steam玩家 vs 英文玩家的评价差异
SELECT
  CASE
    WHEN language IN ('schinese', 'tchinese') THEN '中文玩家'
    WHEN language = 'english'                  THEN '英文玩家'
    ELSE '其他语言'
  END AS player_group,
  COUNT(*)                                                          AS review_count,
  ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0 END) * 100, 1)     AS positive_rate,
  ROUND(AVG(playtime_at_review / 60.0), 1)                         AS avg_playtime_hrs,
  ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
        (ORDER BY playtime_at_review / 60.0), 1)                   AS median_playtime_hrs
FROM fact_reviews
WHERE mat_version_tag = 'V1.1_TimelessBonds'
GROUP BY player_group
ORDER BY review_count DESC;

-- -------------------------------------------------------
-- Query 2: Steam中文评论 — 争议关键词扫描
-- 检查 TapTap "飞白成诗"争议关键词是否出现在同期 Steam 中文评论中
-- -------------------------------------------------------
SELECT
    COUNT(*) AS total_cn_reviews,
    COUNT(*) FILTER (WHERE review_text ILIKE '%物化%') AS hit_wuhua,
    COUNT(*) FILTER (WHERE review_text ILIKE '%媚男%') AS hit_meinan,
    COUNT(*) FILTER (WHERE review_text ILIKE '%删评%' OR review_text ILIKE '%控评%') AS hit_delete,
    COUNT(*) FILTER (WHERE review_text ILIKE '%时装%' OR review_text ILIKE '%衣服%' OR review_text ILIKE '%服装%') AS hit_costume,
    COUNT(*) FILTER (WHERE review_text ILIKE '%擦边%' OR review_text ILIKE '%暴露%') AS hit_sexy,
    COUNT(*) FILTER (WHERE review_text ILIKE '%飞白%') AS hit_feibai
FROM fact_reviews
WHERE mat_version_tag = 'V1.1_TimelessBonds'
  AND mat_language_group = 'chinese';

-- -------------------------------------------------------
-- B-SQL-2: 全版本中英文玩家好评率差异趋势（含 LAG 窗口函数）
-- 追踪每个版本中文玩家 vs 英文玩家的好评率差距，用LAG计算环比变化
-- -------------------------------------------------------
WITH version_lang AS (
  SELECT
    mat_version_tag AS version,
    ROUND(AVG(CASE WHEN language IN ('schinese','tchinese') AND voted_up
              THEN 1.0 ELSE 0 END) /
          NULLIF(AVG(CASE WHEN language IN ('schinese','tchinese')
                    THEN 1.0 ELSE 0 END), 0) * 100, 1)  AS cn_positive_rate,
    ROUND(AVG(CASE WHEN language = 'english' AND voted_up
              THEN 1.0 ELSE 0 END) /
          NULLIF(AVG(CASE WHEN language = 'english'
                    THEN 1.0 ELSE 0 END), 0) * 100, 1)  AS en_positive_rate,
    COUNT(CASE WHEN language IN ('schinese','tchinese') THEN 1 END) AS cn_count,
    COUNT(CASE WHEN language = 'english'                THEN 1 END) AS en_count
  FROM fact_reviews
  WHERE mat_version_tag IS NOT NULL
  GROUP BY mat_version_tag
)
SELECT
  version,
  cn_positive_rate,
  en_positive_rate,
  ROUND(cn_positive_rate - en_positive_rate, 1)                         AS gap_cn_minus_en,
  LAG(cn_positive_rate) OVER (ORDER BY version)                         AS prev_cn_rate,
  ROUND(cn_positive_rate - LAG(cn_positive_rate) OVER (ORDER BY version), 1) AS cn_change_vs_prev,
  cn_count,
  en_count
FROM version_lang
ORDER BY version;

-- 预期结论: V1.6中文好评率约50%，英文约78%，差距28pp；
--           V1.7中文反弹至92.6%，英文86%，差距收窄至-6.6pp（中文反弹更猛）。
--           与模块A的"中文玩家是风向标"发现形成跨平台共振。
