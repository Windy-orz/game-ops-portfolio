"""
全量 DeepSeek LLM 标注脚本
对全部 4756 条评论调用 DeepSeek API，标注情感/反讽/议题/情绪
支持断点续传：中断后重新运行自动跳过已标注的评论
"""

import pandas as pd
import numpy as np
import json
import time
import os
import sys
import requests

# ==================== 配置 ====================
INPUT_FILE = "../燕云十六声_TapTap评论_2025-12-17至今.csv"
OUTPUT_DIR = "../charts_llm/data"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "sentiment_full_llm.csv")
CHECKPOINT_FILE = os.path.join(OUTPUT_DIR, "_checkpoint.csv")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"
LLM_MODEL = "deepseek-chat"
BATCH_SIZE = 5
SAVE_EVERY = 50       # 每 50 批保存 checkpoint
API_DELAY = 0.8        # API 调用间隔（秒）
MAX_RETRIES = 3
# ===============================================

os.makedirs(OUTPUT_DIR, exist_ok=True)


def build_prompt(reviews_batch):
    parts = []
    for item in reviews_batch:
        parts.append(f"[ID:{item['idx']}] 评分{item['score']}星: {item['text']}")
    review_block = "\n\n".join(parts)

    system_prompt = """你是游戏舆情分析师，分析TapTap平台上燕云十六声的玩家评论。
背景：2025年12月，燕云十六声因"飞白成诗"时装设计引发争议。

对每条评论输出JSON数组，每个元素包含：
- id: 评论ID (整数，对应输入中的ID)
- sentiment: 情感分数，-1(极度负面)到1(极度正面)
- sarcasm: 是否阴阳怪气/反讽 (true/false)
- topics: 涉及的议题数组，可选：["物化媚男","群体对立","设定违和","运营作死","改进诉求","其他"]
- emotion: 情绪类别，可选：["愤怒","失望","讽刺","理性","支持","中性"]

关键规则：
1. 低评分(1-2星)中"好玩""爱看""力挺""听劝""推荐""效率""良心""加油"通常是反讽，判为负面
2. "虽然...但是..."句式的情感重点在后半句
3. 纯粹辱骂/情绪宣泄 sentiment∈[-1,-0.7]，理性批评 sentiment∈[-0.5,-0.2]
4. 只输出JSON数组，不要任何其他文字"""

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"分析以下{len(reviews_batch)}条评论：\n\n{review_block}"}
    ]


def call_api(messages, max_retries=MAX_RETRIES):
    for attempt in range(max_retries):
        try:
            resp = requests.post(
                DEEPSEEK_API_URL,
                headers={
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": LLM_MODEL,
                    "messages": messages,
                    "temperature": 0.1,
                    "max_tokens": 2048,
                },
                timeout=60
            )
            if resp.status_code == 200:
                return resp.json()
            else:
                print(f"  [WARN] HTTP {resp.status_code}: {resp.text[:150]}")
                if attempt < max_retries - 1:
                    time.sleep(2 * (attempt + 1))
        except Exception as e:
            print(f"  [WARN] 异常: {e}")
            if attempt < max_retries - 1:
                time.sleep(2 * (attempt + 1))
    return None


def parse_response(response_json):
    content = response_json.get('choices', [{}])[0].get('message', {}).get('content', '')
    content = content.strip()
    if content.startswith('```'):
        content = '\n'.join(content.split('\n')[1:])
        if content.rstrip().endswith('```'):
            content = content.rstrip()[:-3]
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        import re
        match = re.search(r'\[[\s\S]*\]', content)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        print(f"  [WARN] 无法解析响应: {content[:200]}")
        return None


def main():
    if not DEEPSEEK_API_KEY:
        print("[ERR] 未设置 DEEPSEEK_API_KEY 环境变量")
        print("  请在终端执行: $env:DEEPSEEK_API_KEY = 'sk-你的key'")
        sys.exit(1)

    # 加载数据
    print("[Phase] 加载数据...")
    df = pd.read_csv(INPUT_FILE)
    total = len(df)
    print(f"   共 {total} 条评论")

    # 初始化 LLM 列
    for col in ['llm_sentiment', 'llm_sarcasm', 'llm_topics', 'llm_emotion']:
        if col not in df.columns:
            if col == 'llm_sarcasm':
                df[col] = None
            elif col == 'llm_sentiment':
                df[col] = np.nan
            else:
                df[col] = ''

    # 断点续传：加载 checkpoint
    done_ids = set()
    if os.path.exists(CHECKPOINT_FILE):
        cp = pd.read_csv(CHECKPOINT_FILE)
        done_ids = set(cp['_idx'].tolist())
        # 恢复已标注的数据
        for _, row in cp.iterrows():
            idx = row['_idx']
            df.loc[idx, 'llm_sentiment'] = row.get('llm_sentiment', np.nan)
            df.loc[idx, 'llm_sarcasm'] = row.get('llm_sarcasm', None)
            df.loc[idx, 'llm_topics'] = str(row.get('llm_topics', ''))
            df.loc[idx, 'llm_emotion'] = str(row.get('llm_emotion', ''))
        print(f"   从 checkpoint 恢复 {len(done_ids)} 条已标注记录")

    # 找出未标注的
    pending = df.index[~df.index.isin(done_ids)].tolist()
    if not pending:
        print("   所有评论已标注完毕，无需继续。")
        df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8-sig')
        print(f"[OK] 输出已保存: {OUTPUT_FILE}")
        return

    print(f"   待标注: {len(pending)} 条")
    batches = [pending[i:i + BATCH_SIZE] for i in range(0, len(pending), BATCH_SIZE)]
    print(f"   {len(batches)} 次 API 调用\n")

    # 主循环
    batch_count = 0
    for batch_idxs in batches:
        batch_data = []
        for idx in batch_idxs:
            text = str(df.loc[idx, '内容'])[:300]
            score = int(df.loc[idx, '评分'])
            batch_data.append({'idx': idx, 'text': text, 'score': score})

        messages = build_prompt(batch_data)
        resp = call_api(messages)

        if resp:
            parsed = parse_response(resp)
            if parsed and isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and 'id' in item:
                        item_id = item['id']
                        if item_id in df.index:
                            df.loc[item_id, 'llm_sentiment'] = item.get('sentiment', 0)
                            df.loc[item_id, 'llm_sarcasm'] = item.get('sarcasm', False)
                            df.loc[item_id, 'llm_topics'] = ','.join(item.get('topics', []))
                            df.loc[item_id, 'llm_emotion'] = item.get('emotion', '未知')
                            done_ids.add(item_id)
                status = "[OK]"
                bars = f"{len(parsed)}条"
            else:
                status = "[WARN]"
                bars = "解析失败"
                # 写入中性默认值避免卡住这批
                for idx in batch_idxs:
                    if idx not in done_ids:
                        df.loc[idx, 'llm_sentiment'] = 0.0
                        df.loc[idx, 'llm_sarcasm'] = False
                        df.loc[idx, 'llm_topics'] = ''
                        df.loc[idx, 'llm_emotion'] = '未知'
                        done_ids.add(idx)
        else:
            status = "[ERR]"
            bars = "API失败"
            for idx in batch_idxs:
                if idx not in done_ids:
                    df.loc[idx, 'llm_sentiment'] = 0.0
                    df.loc[idx, 'llm_sarcasm'] = False
                    df.loc[idx, 'llm_topics'] = ''
                    df.loc[idx, 'llm_emotion'] = '未知'
                    done_ids.add(idx)

        batch_count += 1
        remaining = total - len(done_ids)
        print(f"  批次 {batch_count}/{len(batches)}: {status} {bars} | "
              f"剩余 {remaining} | 进度 {len(done_ids)/total*100:.1f}%")

        # 每 SAVE_EVERY 批保存 checkpoint
        if batch_count % SAVE_EVERY == 0:
            cp_data = []
            for idx in done_ids:
                cp_data.append({
                    '_idx': idx,
                    'llm_sentiment': df.loc[idx, 'llm_sentiment'],
                    'llm_sarcasm': df.loc[idx, 'llm_sarcasm'],
                    'llm_topics': df.loc[idx, 'llm_topics'],
                    'llm_emotion': df.loc[idx, 'llm_emotion'],
                })
            pd.DataFrame(cp_data).to_csv(CHECKPOINT_FILE, index=False, encoding='utf-8-sig')
            print(f"   [INFO] Checkpoint 已保存 ({len(done_ids)} 条)")

        time.sleep(API_DELAY)

    # 最终保存
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8-sig')
    # 删除 checkpoint
    if os.path.exists(CHECKPOINT_FILE):
        os.remove(CHECKPOINT_FILE)
    print(f"\n[OK] 全量标注完成！")
    print(f"   输出: {OUTPUT_FILE}")
    print(f"   有效标注: {df['llm_sentiment'].notna().sum()} / {total}")


if __name__ == "__main__":
    main()
