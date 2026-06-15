-- 次日/7日/30日留存率 + 周 Cohort 留存矩阵
WITH installs AS (
    SELECT player_id, reg_date::DATE AS cohort_date FROM dim_players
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
          / COUNT(DISTINCT a.player_id) * 100, 1) AS D1_retention_pct,
    ROUND(COUNT(DISTINCT a.player_id) FILTER (WHERE a.day_n = 7)::NUMERIC
          / COUNT(DISTINCT a.player_id) * 100, 1) AS D7_retention_pct,
    ROUND(COUNT(DISTINCT a.player_id) FILTER (WHERE a.day_n = 30)::NUMERIC
          / COUNT(DISTINCT a.player_id) * 100, 1) AS D30_retention_pct
FROM activity a;

-- 周 Cohort 留存矩阵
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
        (DATE_TRUNC('week', b.session_start)::DATE - c.cohort_week) / 7 AS week_n
    FROM fact_behavior b
    JOIN cohort_base c ON b.player_id = c.player_id
    WHERE b.session_start > c.cohort_week
)
SELECT
    cohort_week,
    COUNT(DISTINCT player_id) AS cohort_size,
    ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 1)::NUMERIC
          / COUNT(DISTINCT player_id) * 100, 1) AS W1_pct,
    ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 2)::NUMERIC
          / COUNT(DISTINCT player_id) * 100, 1) AS W2_pct,
    ROUND(COUNT(DISTINCT player_id) FILTER (WHERE week_n = 4)::NUMERIC
          / COUNT(DISTINCT player_id) * 100, 1) AS W4_pct
FROM retention_data
WHERE week_n <= 4
GROUP BY cohort_week
ORDER BY cohort_week
LIMIT 8;
