-- RFM 用户价值分层（面试高频）
WITH rfm_raw AS (
    SELECT
        p.player_id,
        COALESCE(EXTRACT(DAY FROM '2026-05-30'::timestamp - MAX(pay.pay_time)), 365) AS recency_days,
        COUNT(pay.pay_id) AS frequency,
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
        WHEN r_score >= 4 AND m_score <= 2 THEN 'Potential Payer'
        ELSE 'Regular User'
    END AS segment,
    COUNT(*) AS users,
    ROUND(AVG(monetary), 0) AS avg_spend,
    ROUND(AVG(frequency), 1) AS avg_pay_freq,
    ROUND(AVG(recency_days), 0) AS avg_recency_days
FROM rfm_scores
GROUP BY segment
ORDER BY AVG(monetary) DESC;
