from DrissionPage import ChromiumPage
import time
import pandas as pd
from datetime import datetime

# ================= 配置区域 =================
TARGET_DATE_STR = "2025-12-17"
OUTPUT_FILE = f"燕云十六声_TapTap评论_{TARGET_DATE_STR}至今.csv"
# ===========================================

target_timestamp = datetime.strptime(TARGET_DATE_STR, "%Y-%m-%d").timestamp()


def get_taptap_reviews():
    page = ChromiumPage()

    print(f"🚀 正在打开 TapTap 评论区...")
    # 强制尝试按更新时间排序
    page.get('https://www.taptap.cn/app/239798/review?order=update')

    # 开启监听
    page.listen.start('list-by-app')

    print("\n" + "=" * 50)
    print(f"⚠️  重要提示：请手动切换排序！")
    print(f"👉 网页打开后，请务必手动点击【最新】按钮！")
    print(f"✅ 确认无误后，请在这里按【回车键】开始...")
    print("=" * 50 + "\n")
    input()

    print("👀 开始运行，正在采集...")

    all_reviews = []
    seen_ids = set()
    total_count = 0

    # === 新增：连续旧数据计数器 ===
    # 用来防止被中间插队的“老置顶评论”骗了
    consecutive_old_count = 0

    try:
        while True:
            page.scroll.down(800)
            res = page.listen.wait(timeout=2)

            if res:
                json_data = res.response.body
                if not json_data or 'data' not in json_data or 'list' not in json_data['data']:
                    continue

                items = json_data['data']['list']
                if not items:
                    print("🚫 本次加载无数据，继续尝试...")
                    continue

                stop_flag = False

                for item in items:
                    try:
                        moment = item.get('moment', {})
                        if not moment: continue

                        created_time = moment.get('created_time')
                        if not created_time: continue

                        # === 核心修改逻辑 ===
                        # 如果这条数据比目标时间老
                        if created_time < target_timestamp:
                            consecutive_old_count += 1
                            item_date = datetime.fromtimestamp(created_time).strftime('%Y-%m-%d')
                            # 只有当连续 10 条都是旧数据时，才真的停止
                            # 这样可以跳过中间混入的“热门旧评论”
                            if consecutive_old_count >= 10:
                                stop_flag = True
                                print(
                                    f"\n🛑 连续监测到 10 条早于 {TARGET_DATE_STR} 的数据（最后一条: {item_date}），判定采集结束。")
                                break
                            else:
                                # 只是跳过这一条，不要 break，继续看下一条
                                # print(f"  [跳过] 发现一条混入的旧数据: {item_date}")
                                continue
                        else:
                            # 如果遇到了新数据，计数器归零！
                            # 这说明刚才那个旧数据只是插队的，后面还有新的
                            consecutive_old_count = 0
                        # ===================

                        review_id = moment.get('id_str')
                        if review_id in seen_ids: continue
                        seen_ids.add(review_id)

                        review_info = moment.get('review', {})
                        author_info = moment.get('author', {}).get('user', {})

                        played_seconds = review_info.get('played_spent', 0)
                        played_hours = round(played_seconds / 3600, 1)

                        content = review_info.get('contents', {}).get('text', '')
                        score = review_info.get('score', 0)
                        author_name = author_info.get('name', '未知用户')
                        device = moment.get('device', '')
                        date_str = datetime.fromtimestamp(created_time).strftime('%Y-%m-%d %H:%M:%S')

                        all_reviews.append({
                            '发布时间': date_str,
                            '昵称': author_name,
                            '评分': score,
                            '游戏时长(小时)': played_hours,
                            '游戏时长(秒)': played_seconds,
                            '内容': content,
                            '设备': device
                        })

                        total_count += 1
                        print(f"\r✅ 已采集 {total_count} 条 | 最新: {date_str} - {author_name[:5]}", end="")

                    except Exception:
                        continue

                if stop_flag:
                    break

            time.sleep(0.5)

    except KeyboardInterrupt:
        print("\n👋 用户手动停止。")
    finally:
        print(f"\n\n🎉 爬取结束！总共获取: {len(all_reviews)} 条评论。")
        if all_reviews:
            df = pd.DataFrame(all_reviews)
            # 最终再排一次序，保证整齐
            df = df.sort_values(by='发布时间', ascending=False)
            df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8-sig')
            print(f"📂 数据已保存至: {OUTPUT_FILE}")


if __name__ == "__main__":
    get_taptap_reviews()