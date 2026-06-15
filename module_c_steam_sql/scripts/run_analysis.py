"""
SQL 分析查询 — 在真实 Steam 评论数据上运行并输出结果
用法: python scripts/run_analysis.py
"""
import os, sys, psycopg2

env = {}
with open('.env', 'r', encoding='utf-8') as f:
    for line in f:
        if '=' in line and not line.startswith('#'):
            k, v = line.strip().split('=', 1)
            env[k] = v

conn = psycopg2.connect(
    host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)),
    user=env.get('DB_USER', 'postgres'), password=env.get('DB_PASSWORD', ''),
    dbname=env.get('DB_NAME', 'yanyun_ops'))

cur = conn.cursor()


def run_query(title, sql, fetch=10):
    """执行 SQL 并打印结果"""
    print(f'\n{"="*70}')
    print(f'  {title}')
    print(f'{"="*70}')
    try:
        cur.execute(sql)
        rows = cur.fetchmany(fetch) if fetch else cur.fetchall()
        if cur.description:
            cols = [d[0] for d in cur.description]
            print(f'  {" | ".join(cols)}')
            print(f'  {"-"*60}')
            for row in rows:
                print(f'  {" | ".join(str(v)[:40] for v in row)}')
            if fetch:
                remaining = cur.rowcount - fetch
                if remaining > 0:
                    print(f'  ... (+{remaining} more rows)')
        else:
            print('  (no rows returned)')
    except Exception as e:
        print(f'  ERROR: {e}')


# ============================================================
# Query 1: 各版本好评率趋势 — 版本效果评估
# ============================================================
run_query('Query 1: 版本好评率趋势', """
    SELECT
        mat_version_tag AS version,
        COUNT(*) AS reviews,
        ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct,
        ROUND(AVG(playtime_forever / 60.0), 1) AS avg_hours,
        ROUND(AVG(games_owned), 0) AS avg_games,
        COUNT(*) FILTER (WHERE language = 'english') AS english,
        COUNT(*) FILTER (WHERE language IN ('schinese', 'tchinese')) AS chinese,
        COUNT(*) FILTER (WHERE language NOT IN ('english', 'schinese', 'tchinese')) AS other_lang
    FROM fact_reviews
    WHERE mat_version_tag IS NOT NULL
    GROUP BY mat_version_tag
    ORDER BY MIN(timestamp_created)
""")

# ============================================================
# Query 2: 按玩家 playtime 分层的评价差异（用户分层）
# ============================================================
run_query('Query 2: Playtime分段 vs 好评率', """
    SELECT
        mat_playtime_bucket AS player_type,
        COUNT(*) AS reviews,
        ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct,
        ROUND(AVG(playtime_forever / 60.0), 1) AS avg_hours,
        ROUND(AVG(games_owned), 0) AS avg_games,
        ROUND(AVG(votes_up), 0) AS avg_votes
    FROM fact_reviews
    WHERE mat_playtime_bucket IS NOT NULL
    GROUP BY mat_playtime_bucket
    ORDER BY AVG(playtime_forever) DESC
""")

# ============================================================
# Query 3: 不同语言的版本偏好（区域分析）
# ============================================================
run_query('Query 3: 语言组 vs 版本好评率', """
    SELECT
        mat_language_group AS lang_group,
        mat_version_tag AS version,
        COUNT(*) AS reviews,
        ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct
    FROM fact_reviews
    WHERE mat_version_tag IS NOT NULL AND mat_language_group != 'other'
    GROUP BY mat_language_group, mat_version_tag
    ORDER BY mat_language_group, MIN(timestamp_created)
""", fetch=16)

# ============================================================
# Query 4: 流失风险代理指标 — 近期活跃 vs 总时长的衰减比
# ============================================================
run_query('Query 4: 活跃衰减分析（流失代用指标）', """
    WITH activity_decay AS (
        SELECT
            mat_version_tag AS version,
            CASE
                WHEN playtime_2weeks = 0 THEN 'inactive_recent'
                WHEN playtime_2weeks::float / NULLIF(playtime_forever, 0) < 0.05 THEN 'declining'
                WHEN playtime_2weeks::float / NULLIF(playtime_forever, 0) < 0.20 THEN 'moderate'
                ELSE 'active'
            END AS activity_status,
            COUNT(*) AS cnt,
            ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct
        FROM fact_reviews
        WHERE playtime_forever > 60 AND mat_version_tag IS NOT NULL
        GROUP BY mat_version_tag, activity_status
    )
    SELECT * FROM activity_decay
    ORDER BY version, activity_status
""", fetch=32)

# ============================================================
# Query 5: 付费渠道 vs 免费获取的评价对比（自然A/B）
# ============================================================
run_query('Query 5: 付费渠道 vs 免费获取对比', """
    SELECT
        CASE WHEN steam_purchase THEN 'Steam Purchase' ELSE 'Free/Redeemed' END AS acquisition,
        COUNT(*) AS reviews,
        ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct,
        ROUND(AVG(playtime_forever / 60.0), 1) AS avg_hours,
        ROUND(AVG(games_owned), 0) AS avg_games,
        ROUND(AVG(votes_up), 0) AS avg_votes
    FROM fact_reviews
    GROUP BY steam_purchase
""")

# ============================================================
# Query 6: 重度差评玩家画像（PERCENTILE_CONT 动态边界）
# ============================================================
run_query('Query 6: 重度差评玩家画像（PERCENTILE_CONT动态分群）', """
    WITH boundaries AS (
        SELECT
            PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY playtime_forever) AS p25,
            PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY playtime_forever) AS p75
        FROM fact_reviews
    )
    SELECT
        CASE
            WHEN f.playtime_forever <= b.p25 THEN '轻度(<=P25)'
            WHEN f.playtime_forever <= b.p75 THEN '中度(P25-P75)'
            ELSE '重度(>P75)'
        END AS segment,
        COUNT(*) AS neg_reviews,
        ROUND(AVG(f.playtime_forever / 60.0)::NUMERIC, 1) AS avg_hours,
        ROUND(AVG(f.games_owned)::NUMERIC, 0) AS avg_games,
        ROUND(AVG(f.votes_up)::NUMERIC, 0) AS avg_votes
    FROM fact_reviews f, boundaries b
    WHERE f.voted_up = FALSE
    GROUP BY segment
    ORDER BY AVG(f.playtime_forever)
""")

# ============================================================
# Query 7: 次日/7日/30日留存率 — 核心留存指标
# ============================================================
run_query('Query 7: 次日/7日/30日留存率', """
    WITH installs AS (
        SELECT player_id, reg_date::DATE AS cohort_date
        FROM dim_players
    ),
    activity AS (
        SELECT DISTINCT
            b.player_id,
            b.session_start::DATE AS active_date,
            i.cohort_date,
            (b.session_start::DATE - i.cohort_date) AS day_n
        FROM fact_behavior b
        JOIN installs i ON b.player_id = i.player_id
    )
    SELECT
        'Overall' AS cohort,
        COUNT(DISTINCT a.player_id) AS total_users,
        ROUND(COUNT(DISTINCT a.player_id) FILTER (WHERE a.day_n = 1)::NUMERIC
              / COUNT(DISTINCT a.player_id) * 100, 1) AS D1_pct,
        ROUND(COUNT(DISTINCT a.player_id) FILTER (WHERE a.day_n = 7)::NUMERIC
              / COUNT(DISTINCT a.player_id) * 100, 1) AS D7_pct,
        ROUND(COUNT(DISTINCT a.player_id) FILTER (WHERE a.day_n = 30)::NUMERIC
              / COUNT(DISTINCT a.player_id) * 100, 1) AS D30_pct
    FROM activity a
""")

# ============================================================
# Query 8: Cohort 留存矩阵（按注册周分组）
# ============================================================
run_query('Query 8: 周 Cohort 留存矩阵', """
    WITH cohort_base AS (
        SELECT
            player_id,
            DATE_TRUNC('week', reg_date)::DATE AS cohort_week
        FROM dim_players
        WHERE reg_date >= '2025-11-16'
    ),
    retention_data AS (
        SELECT DISTINCT
            c.cohort_week,
            c.player_id,
            DATE_TRUNC('week', b.session_start)::DATE AS active_week,
            EXTRACT(WEEK FROM b.session_start) - EXTRACT(WEEK FROM c.cohort_week) AS week_n
        FROM fact_behavior b
        JOIN cohort_base c ON b.player_id = c.player_id
        WHERE b.session_start > c.cohort_week
    )
    SELECT
        cohort_week,
        COUNT(DISTINCT player_id) AS cohort_size,
        ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 0)::NUMERIC
              / COUNT(DISTINCT player_id) * 100, 1) AS Week0_pct,
        ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 1)::NUMERIC
              / COUNT(DISTINCT player_id) * 100, 1) AS Week1_pct,
        ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 2)::NUMERIC
              / COUNT(DISTINCT player_id) * 100, 1) AS Week2_pct,
        ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 4)::NUMERIC
              / COUNT(DISTINCT player_id) * 100, 1) AS Week4_pct
    FROM retention_data
    WHERE week_n <= 4
    GROUP BY cohort_week
    ORDER BY cohort_week
    LIMIT 8
""")

# ============================================================
# Query 9: RFM 用户分层（面试高频）
# ============================================================
run_query('Query 9: RFM 用户价值分层', """
    WITH rfm_raw AS (
        SELECT
            p.player_id,
            EXTRACT(DAY FROM '2026-05-30'::timestamp - MAX(pay.pay_time)) AS recency_days,
            COUNT(*) AS frequency,
            COALESCE(SUM(pay.amount), 0) AS monetary
        FROM dim_players p
        LEFT JOIN fact_pay pay ON p.player_id = pay.player_id
        GROUP BY p.player_id
    ),
    rfm_scores AS (
        SELECT *,
            NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
            NTILE(5) OVER (ORDER BY frequency ASC) AS f_score,
            NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
        FROM rfm_raw
    )
    SELECT
        CASE
            WHEN r_score <= 2 AND m_score >= 4 THEN 'Whale At-Risk'
            WHEN r_score >= 4 AND m_score >= 4 THEN 'Active Whale'
            WHEN r_score >= 4 AND m_score <= 2 THEN 'Potential New Payer'
            ELSE 'Regular User'
        END AS segment,
        COUNT(*) AS users,
        ROUND(AVG(monetary), 0) AS avg_spend,
        ROUND(AVG(frequency), 1) AS avg_pay_freq,
        ROUND(AVG(recency_days), 0) AS avg_recency_days
    FROM rfm_scores
    GROUP BY segment
    ORDER BY AVG(monetary) DESC
""")

# ============================================================
# Query 10: 多表JOIN综合查询 — 找出"核心用户"
# ============================================================
run_query('Query 10: 多表JOIN核心用户筛选', """
    SELECT
        dp.player_id, dp.channel, dp.region,
        fr.mat_version_tag AS review_version,
        ROUND(fr.playtime_forever / 60.0, 1) AS playtime_hrs_at_review,
        pay_summary.total_paid,
        behavior_summary.active_days
    FROM dim_players dp
    JOIN fact_reviews fr
        ON dp.steam_id = fr.steam_id AND fr.voted_up = TRUE
    JOIN (
        SELECT player_id, SUM(amount) AS total_paid
        FROM fact_pay
        GROUP BY player_id
    ) pay_summary ON dp.player_id = pay_summary.player_id
    JOIN (
        SELECT player_id, COUNT(DISTINCT session_start::DATE) AS active_days
        FROM fact_behavior
        GROUP BY player_id
        HAVING COUNT(DISTINCT session_start::DATE) >= 30
    ) behavior_summary ON dp.player_id = behavior_summary.player_id
    ORDER BY pay_summary.total_paid DESC
    LIMIT 10
""", fetch=10)

# ============================================================
# EXPLAIN ANALYZE — 查询性能展示
# ============================================================
print(f'\n{"="*70}')
print('  EXPLAIN ANALYZE — 版本好评率查询性能')
print(f'{"="*70}')
try:
    cur.execute("""
        EXPLAIN ANALYZE
        SELECT
            mat_version_tag AS version,
            COUNT(*) AS reviews,
            ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS positive_pct
        FROM fact_reviews
        WHERE mat_version_tag IS NOT NULL
        GROUP BY mat_version_tag
        ORDER BY MIN(timestamp_created)
    """)
    for row in cur.fetchall():
        print(f'  {row[0]}')
except Exception as e:
    print(f'  ERROR: {e}')

cur.close()
conn.close()
print(f'\n{"="*70}')
print('  Analysis complete.')
print(f'{"="*70}')
