"""
导入 Steam 评论到 PostgreSQL
用法: python scripts/import_reviews.py
"""
import os, sys, json, glob, psycopg2
from datetime import datetime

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

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'reviews_raw')

conn = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname='yanyun_ops')
conn.autocommit = True
cur = conn.cursor()

total_inserted = 0
version_counts = {}

for fpath in sorted(glob.glob(os.path.join(DATA_DIR, 'V*.json'))):
    fname = os.path.basename(fpath)
    version_tag = fname.replace('.json', '')

    with open(fpath, 'r', encoding='utf-8') as f:
        reviews = json.load(f)

    inserted = 0
    for rev in reviews:
        # 解析 timestamp
        ts_created = datetime.fromtimestamp(rev.get('timestamp_created', 0))
        ts_updated = datetime.fromtimestamp(rev.get('timestamp_updated', 0)) if rev.get('timestamp_updated') else None
        last_played_dt = datetime.fromtimestamp(rev.get('last_played', 0)) if rev.get('last_played') else None

        # Playtime bucket
        hours = rev.get('playtime_forever', 0) / 60
        if hours < 10:
            playtime_bucket = 'light (<10h)'
        elif hours < 50:
            playtime_bucket = 'medium (10-50h)'
        else:
            playtime_bucket = 'heavy (50h+)'

        # Language group
        lang = rev.get('language', 'english')
        if lang in ('schinese', 'tchinese'):
            lang_group = 'chinese'
        elif lang == 'english':
            lang_group = 'english'
        else:
            lang_group = 'other'

        try:
            cur.execute("""
                INSERT INTO fact_reviews (
                    recommendationid, steam_id, review_text, voted_up, language,
                    timestamp_created, timestamp_updated,
                    playtime_at_review, playtime_forever, playtime_2weeks,
                    last_played, games_owned, author_reviews,
                    steam_purchase, received_for_free, early_access,
                    votes_up, votes_funny, comment_count, weighted_score,
                    mat_version_tag, mat_playtime_bucket, mat_language_group
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s
                ) ON CONFLICT (recommendationid) DO NOTHING
            """, (
                rev['recommendationid'], rev.get('steam_id', ''), rev.get('review', ''),
                rev.get('voted_up', False), lang,
                ts_created, ts_updated,
                rev.get('playtime_at_review', 0), rev.get('playtime_forever', 0),
                rev.get('playtime_last_two_weeks', 0),
                last_played_dt, rev.get('num_games_owned', 0), rev.get('num_reviews', 0),
                rev.get('steam_purchase', False), rev.get('received_for_free', False),
                rev.get('written_during_early_access', False),
                rev.get('votes_up', 0), rev.get('votes_funny', 0),
                rev.get('comment_count', 0), rev.get('weighted_vote_score', '0'),
                version_tag, playtime_bucket, lang_group,
            ))
            inserted += 1
        except Exception as e:
            print(f'  Error on {rev["recommendationid"][:20]}: {e}')

    version_counts[version_tag] = inserted
    total_inserted += inserted
    print(f'[OK] {version_tag}: {inserted} reviews inserted')

cur.close()
conn.close()

print(f'\n=== Import complete: {total_inserted} total reviews ===')
for v, c in version_counts.items():
    print(f'  {v}: {c}')
