"""
生成拟真玩家/行为/付费数据（帕累托 + 对数正态分布）
用法: python scripts/generate_data.py
"""
import os, sys, psycopg2
import numpy as np
import scipy.stats as stats
from datetime import datetime, timedelta

# 读取 .env
env = {}
with open('.env', 'r', encoding='utf-8') as f:
    for line in f:
        if '=' in line and not line.startswith('#'):
            k, v = line.strip().split('=', 1)
            env[k] = v

HOST = env.get('DB_HOST', 'localhost')
PORT = int(env.get('DB_PORT', 5432))
USER = env.get('DB_USER', 'postgres')
PASSWORD = env.get('DB_PASSWORD', '')

np.random.seed(42)  # 可复现

NUM_PLAYERS = 5000
LAUNCH_DATE = datetime(2025, 11, 14)
ANALYSIS_DATE = datetime(2026, 5, 30)

conn = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname='yanyun_ops')
conn.autocommit = True
cur = conn.cursor()

# ============================================================
# 1. 生成玩家数据 (dim_players)
# ============================================================
print('[1/3] Generating dim_players...')

# 注册日期：从上线日到分析日均匀分布
reg_dates = [LAUNCH_DATE + timedelta(days=int(d)) for d in
             np.random.uniform(0, (ANALYSIS_DATE - LAUNCH_DATE).days, NUM_PLAYERS)]

# 活跃天数：对数正态分布（大多数玩家几天后流失）
active_days_raw = stats.lognorm.rvs(s=1.1, scale=8, size=NUM_PLAYERS).astype(int)
active_days = np.clip(active_days_raw, 1, 180)

# 总 playtime（小时）：对数正态
playtime_hours = stats.lognorm.rvs(s=1.2, scale=30, size=NUM_PLAYERS)
playtime_total = (playtime_hours * 60).astype(int)  # 转分钟

# 近两周 playtime：占总时长的比例随活跃度衰减
decay_ratio = np.random.beta(1, 5, NUM_PLAYERS)
playtime_2w = (playtime_total * decay_ratio).astype(int)

channels = np.random.choice(['Steam', 'Steam', 'Steam', 'Steam', 'Epic', 'PS5'], NUM_PLAYERS)
regions = np.random.choice(['NA', 'EU', 'ASIA', 'NA', 'EU', 'NA', 'EU', 'OTHER'], NUM_PLAYERS)
languages = np.random.choice(['english', 'english', 'english', 'schinese', 'japanese', 'korean', 'german', 'french'], NUM_PLAYERS)

inserted = 0
for i in range(NUM_PLAYERS):
    cur.execute("""
        INSERT INTO dim_players (reg_date, playtime_total, playtime_2weeks, channel, region, language_pref)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (reg_dates[i], int(playtime_total[i]), int(playtime_2w[i]),
          channels[i], regions[i], languages[i]))
    inserted += 1

# Get the player_id range we just created
cur.execute("SELECT MIN(player_id), MAX(player_id) FROM dim_players")
min_id, max_id = cur.fetchone()
print(f'[OK] {inserted} players created (id {min_id}-{max_id})')

# ============================================================
# 2. 生成行为数据 (fact_behavior)
# ============================================================
print('[2/3] Generating fact_behavior...')

# 每个玩家的 session 天数 = active_days（按一定概率每天生成 1-2 个 session）
total_events = 0
batch = []
for i in range(NUM_PLAYERS):
    player_id = min_id + i
    days = min(active_days[i], (reg_dates[i] - LAUNCH_DATE).days + 1)
    if days < 1:
        continue

    for d in range(days):
        event_date = reg_dates[i] + timedelta(days=d)
        # 每天 1-2 个 session
        for _ in range(np.random.choice([1, 1, 1, 2])):
            session_minutes = int(np.random.exponential(30))
            session_sec = max(60, session_minutes * 60)
            event_type = np.random.choice(
                ['session_start', 'session_start', 'session_start', 'quest_complete', 'pvp_match'],
                p=[0.5, 0.2, 0.1, 0.1, 0.1]
            )
            batch.append((int(player_id), event_date, int(session_sec), str(event_type)))
            total_events += 1

# Batch insert for performance
from psycopg2.extras import execute_values
execute_values(cur, """
    INSERT INTO fact_behavior (player_id, session_start, session_duration, event_type)
    VALUES %s
""", batch, page_size=1000)

print(f'[OK] {total_events} behavior events inserted')

# ============================================================
# 3. 生成付费数据 (fact_pay)
# ============================================================
print('[3/3] Generating fact_pay...')

# 付费率 15%（Steam F2P games typical）
paying_players = np.random.choice(NUM_PLAYERS, size=int(NUM_PLAYERS * 0.15), replace=False)
num_payments = 0
pay_batch = []

for idx in paying_players:
    player_id = min_id + idx
    # 付费金额：帕累托分布（模拟 80/20 规律）
    num_pays = np.random.choice([1, 1, 1, 2, 2, 3, 5, 10], p=[0.3, 0.2, 0.15, 0.1, 0.1, 0.08, 0.05, 0.02])
    for _ in range(num_pays):
        raw = stats.pareto.rvs(b=1.2, scale=6.0, size=1)[0]
        amount = float(np.clip(raw, 6.0, 648.0).round(2))
        pay_date = reg_dates[idx] + timedelta(days=int(np.random.uniform(0, active_days[idx])))
        if pay_date > ANALYSIS_DATE:
            pay_date = ANALYSIS_DATE
        pay_type = np.random.choice(
            ['iap', 'monthly_pass', 'battle_pass'],
            p=[0.5, 0.3, 0.2]
        )
        pay_batch.append((int(player_id), float(amount), pay_date, str(pay_type)))
        num_payments += 1

execute_values(cur, """
    INSERT INTO fact_pay (player_id, amount, pay_time, pay_type)
    VALUES %s
""", pay_batch, page_size=1000)

print(f'[OK] {num_payments} payment records ({len(paying_players)} paying players / {len(paying_players)/NUM_PLAYERS*100:.1f}% pay rate)')
print(f'  Total revenue: ¥{sum(p[1] for p in pay_batch):,.2f}')
print(f'  Avg per paying: ¥{sum(p[1] for p in pay_batch)/len(paying_players):.2f}')
top5 = sorted(pay_batch, key=lambda x: x[1], reverse=True)[:int(len(pay_batch)*0.05)]
print(f'  Top 5% revenue share: ¥{sum(p[1] for p in top5):,.2f} ({sum(p[1] for p in top5)/sum(p[1] for p in pay_batch)*100:.1f}%)')

cur.close()
conn.close()
print('\nData generation complete.')
