-- ============================================================
-- 燕云十六声 Steam 运营分析数据库 — Schema DDL
-- 参考: steam-dataset-2025 schema, 适配 PostgreSQL 16+
-- ============================================================

-- 1. 玩家维度表 (30% 真实 Steam 数据 + 70% 拟真)
CREATE TABLE dim_players (
    player_id           BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    steam_id            TEXT UNIQUE,                    -- Steam 作者 ID (真实)
    reg_date            DATE NOT NULL DEFAULT '2025-11-14',
    channel             TEXT DEFAULT 'Steam',            -- 获客渠道
    region              TEXT DEFAULT 'unknown',          -- 地区推测
    playtime_total      INTEGER DEFAULT 0,               -- 总时长(分), 来自 Steam API
    playtime_2weeks     INTEGER DEFAULT 0,               -- 近两周时长(分)
    games_owned         INTEGER DEFAULT 0,               -- Steam 游戏库大小
    review_count        INTEGER DEFAULT 0,               -- 历史评论数
    last_played         TIMESTAMP,                       -- 最后游玩时间
    language_pref       TEXT DEFAULT 'english',          -- 主要评论语言
    persona_tag         TEXT DEFAULT 'unknown',          -- 玩家类型标签
    created_at          TIMESTAMP DEFAULT NOW()
);

-- 2. 评论表 (100% 真实 Steam 数据)
CREATE TABLE fact_reviews (
    recommendationid    TEXT PRIMARY KEY,                -- Steam 评论唯一 ID
    player_id           BIGINT REFERENCES dim_players(player_id),
    steam_id            TEXT,                            -- 作者 Steam ID
    review_text         TEXT NOT NULL,                   -- 原始评论文本
    voted_up            BOOLEAN NOT NULL,                -- true=推荐, false=不推荐
    language            TEXT DEFAULT 'english',
    timestamp_created   TIMESTAMP NOT NULL,
    timestamp_updated   TIMESTAMP,
    playtime_at_review  INTEGER DEFAULT 0,               -- 写评论时的时长(分)
    playtime_forever    INTEGER DEFAULT 0,               -- 总游戏时长(分)
    playtime_2weeks     INTEGER DEFAULT 0,               -- 近两周时长(分)
    last_played         TIMESTAMP,
    games_owned         INTEGER DEFAULT 0,
    author_reviews      INTEGER DEFAULT 0,               -- 作者的评论总数
    steam_purchase      BOOLEAN DEFAULT FALSE,
    received_for_free   BOOLEAN DEFAULT FALSE,
    early_access        BOOLEAN DEFAULT FALSE,
    votes_up            INTEGER DEFAULT 0,
    votes_funny         INTEGER DEFAULT 0,
    comment_count       INTEGER DEFAULT 0,
    weighted_score      NUMERIC(10,8) DEFAULT 0,

    -- AI 标注字段 (通过 label_reviews.py 填充)
    ai_sentiment        TEXT,                            -- positive/negative/neutral
    ai_churn_risk       BOOLEAN,                         -- 是否暗示弃游
    ai_topics           TEXT[],                          -- 议题标签数组
    ai_intensity        INTEGER CHECK (ai_intensity BETWEEN 1 AND 5),
    ai_labeled_at       TIMESTAMP,

    -- 物化列 (预计算的常用查询字段)
    mat_version_tag     TEXT,                            -- V1.0/V1.1/...
    mat_playtime_bucket TEXT,                            -- 'light(<10h)' / 'medium(10-50h)' / 'heavy(50h+)'
    mat_language_group  TEXT,                            -- 'english' / 'chinese' / 'other'

    created_at          TIMESTAMP DEFAULT NOW()
);

-- 3. 实时在线人数表 (100% 真实, 轮询积累)
CREATE TABLE fact_player_count (
    id                  BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    player_count        INTEGER NOT NULL,
    recorded_at         TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 4. 付费流水表 (100% 拟真, 帕累托分布生成)
CREATE TABLE fact_pay (
    pay_id              BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    player_id           BIGINT REFERENCES dim_players(player_id),
    amount              NUMERIC(10,2) NOT NULL CHECK (amount >= 0),
    pay_time            TIMESTAMP NOT NULL,
    pay_type            TEXT DEFAULT 'iap',              -- iap / monthly_pass / battle_pass
    currency            TEXT DEFAULT 'CNY'
);

-- 5. 行为日志表 (100% 拟真, 对数正态分布生成)
CREATE TABLE fact_behavior (
    event_id            BIGINT PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
    player_id           BIGINT REFERENCES dim_players(player_id),
    session_start       TIMESTAMP NOT NULL,
    session_duration    INTEGER DEFAULT 0,               -- 秒
    event_type          TEXT DEFAULT 'session_start'     -- session_start / quest_complete / pvp_match
);

-- ============================================================
-- 索引
-- ============================================================
CREATE INDEX idx_reviews_created    ON fact_reviews (timestamp_created);
CREATE INDEX idx_reviews_version    ON fact_reviews (mat_version_tag);
CREATE INDEX idx_reviews_voted      ON fact_reviews (voted_up);
CREATE INDEX idx_reviews_language   ON fact_reviews (language);
CREATE INDEX idx_reviews_playtime   ON fact_reviews (mat_playtime_bucket);
CREATE INDEX idx_reviews_sentiment  ON fact_reviews (ai_sentiment);
CREATE INDEX idx_reviews_churn      ON fact_reviews (ai_churn_risk);
CREATE INDEX idx_reviews_player     ON fact_reviews (player_id);

CREATE INDEX idx_pay_player         ON fact_pay (player_id);
CREATE INDEX idx_pay_time           ON fact_pay (pay_time);

CREATE INDEX idx_behavior_player    ON fact_behavior (player_id);
CREATE INDEX idx_behavior_time      ON fact_behavior (session_start);

CREATE INDEX idx_playercount_time   ON fact_player_count (recorded_at);

CREATE INDEX idx_players_steamid    ON dim_players (steam_id);
CREATE INDEX idx_players_persona    ON dim_players (persona_tag);

-- ============================================================
-- 物化视图: 版本摘要 (预计算每个版本的关键指标)
-- ============================================================
CREATE MATERIALIZED VIEW mv_version_summary AS
SELECT
    mat_version_tag AS version,
    COUNT(*) AS review_count,
    ROUND(AVG(CASE WHEN voted_up THEN 1.0 ELSE 0.0 END) * 100, 1) AS pos_rate_pct,
    ROUND(AVG(playtime_forever / 60.0), 1) AS avg_playtime_hours,
    ROUND(AVG(games_owned), 0) AS avg_games_owned,
    COUNT(*) FILTER (WHERE language = 'english') AS english_count,
    COUNT(*) FILTER (WHERE language IN ('schinese', 'tchinese')) AS chinese_count,
    COUNT(*) FILTER (WHERE ai_churn_risk = TRUE) AS churn_risk_count,
    ROUND(AVG(ai_intensity) FILTER (WHERE ai_sentiment = 'negative'), 1) AS avg_neg_intensity
FROM fact_reviews
WHERE mat_version_tag IS NOT NULL
GROUP BY mat_version_tag
ORDER BY version;
