"""
建库 + 跑 DDL — 一键执行
用法: python scripts/setup_database.py
"""
import os, sys, psycopg2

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
DB_NAME = env.get('DB_NAME', 'yanyun_ops')


def create_database():
    """创建数据库（如果不存在）"""
    conn = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname='postgres')
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(f"SELECT 1 FROM pg_database WHERE datname='{DB_NAME}'")
    if not cur.fetchone():
        cur.execute(f'CREATE DATABASE {DB_NAME}')
        print(f'[OK] Database "{DB_NAME}" created')
    else:
        print(f'[OK] Database "{DB_NAME}" already exists')
    cur.close()
    conn.close()


def run_ddl():
    """执行 schema DDL"""
    conn = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname=DB_NAME)
    conn.autocommit = True
    cur = conn.cursor()

    ddl_path = os.path.join(os.path.dirname(__file__), '..', 'sql', '01_schema_ddl.sql')
    with open(ddl_path, 'r', encoding='utf-8') as f:
        sql = f.read()

    # Drop existing tables first (clean reset)
    cur.execute("""
        DO $$ DECLARE r RECORD;
        BEGIN
            FOR r IN (SELECT tablename FROM pg_tables WHERE schemaname='public') LOOP
                EXECUTE 'DROP TABLE IF EXISTS ' || quote_ident(r.tablename) || ' CASCADE';
            END LOOP;
        END $$;
    """)
    print('[OK] Old tables dropped')

    # Execute entire DDL at once
    cur.execute(sql)
    cur.close()
    conn.close()
    print('[OK] DDL executed')


def verify():
    """验证表是否创建成功"""
    conn = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname=DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = cur.fetchall()
    for (name,) in tables:
        cur.execute(f'SELECT COUNT(*) FROM {name}')
        cnt = cur.fetchone()[0]
        print(f'  {name:25s} {cnt:>8d} rows')
    cur.close()
    conn.close()


if __name__ == '__main__':
    print('=' * 50)
    print('Setting up yanyun_ops database...')
    print('=' * 50)
    create_database()
    run_ddl()
    print()
    verify()
    print('\nSetup complete.')
