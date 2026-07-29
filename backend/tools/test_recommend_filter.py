"""
测试推荐页岗位筛选流程。

流程：点推荐 tab → 检查当前岗位筛选 → 不匹配则切换 → 截图确认 → 停止（不点打招呼）。

用法：
    python tools/test_recommend_filter.py

前置：
- BOSS 直聘客户端已打开
- .env 已配 LLM_API_KEY / LLM_BASE_URL
- settings.yaml 里 recommend_position_filter 坐标已填
- jd_positions 表有至少一个活跃岗位
"""

import asyncio
import io
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from src.llm.client import LLMClient
from src.perception.analyzer import ScreenAnalyzer
from src.perception.capture import create_capture
from src.utils.config_loader import load_config


def hr(title: str = ""):
    line = "=" * 80
    if title:
        print(f"\n{line}\n[ {title} ]\n{line}", flush=True)
    else:
        print(line, flush=True)


async def get_target_position() -> str | None:
    """从 DB 取第一个活跃岗位"""
    try:
        from src.db.database import get_pool
        import aiomysql
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT title FROM jd_positions WHERE is_active = 1 ORDER BY created_at ASC LIMIT 1"
                )
                row = await cur.fetchone()
        return row["title"] if row else None
    except Exception as e:
        print(f"[WARN] 无法从数据库获取岗位: {e}", flush=True)
        return None


async def main():
    cfg = load_config()
    capture = create_capture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)

    hr("配置")
    filter_pos = cfg.screen.recommend_position_filter
    print(f"  recommend_tab         : {cfg.screen.recommend_tab}")
    print(f"  recommend_position_filter : {filter_pos}")

    hr("1. 获取目标岗位")
    target = await get_target_position()
    if not target:
        print("  [ERROR] 无活跃岗位，退出")
        return
    print(f"  目标岗位: {target}")

    hr("2. 切到 BOSS 窗口 → 点推荐 tab")
    capture.activate_window()
    time.sleep(0.5)

    recommend_pos = cfg.screen.recommend_tab
    rx, ry = capture.img_to_screen(recommend_pos.img_x, recommend_pos.img_y)
    import pyautogui
    pyautogui.click(rx, ry)
    print(f"  已点击推荐 tab ({rx}, {ry})")
    print("  等待 10s 加载...", flush=True)
    time.sleep(10)

    hr("3. 截图 → 检查当前岗位筛选")
    coord_path = capture.screenshot_for_coord("detect")
    print(f"  截图: {coord_path}")
    t0 = time.time()
    result = await analyzer.check_recommend_position_filter(coord_path, target)
    dt = time.time() - t0
    print(f"  耗时: {dt:.2f}s")
    print(f"  当前岗位: {result.get('current_position')}")
    print(f"  是否匹配: {result.get('matches')}")

    if result.get("matches"):
        hr("4. 已匹配，无需切换")
    else:
        hr("4. 不匹配，点击筛选下拉")
        if filter_pos is None or (filter_pos.img_x == 0 and filter_pos.img_y == 0):
            print("  [ERROR] recommend_position_filter 坐标未配置")
            capture.switch_back()
            return

        fx, fy = capture.img_to_screen(filter_pos.img_x, filter_pos.img_y)
        pyautogui.click(fx, fy)
        print(f"  已点击筛选区域 ({fx}, {fy})")
        time.sleep(0.8)

        hr("5. 截图 → 在下拉列表中定位目标岗位")
        coord_path2 = capture.screenshot_for_coord("detect")
        print(f"  截图: {coord_path2}")
        t0 = time.time()
        item_info = await analyzer.locate_recommend_position_item(coord_path2, target)
        dt = time.time() - t0
        print(f"  耗时: {dt:.2f}s")
        print(f"  找到: {item_info.get('found')}")
        if item_info.get("found"):
            print(f"  坐标: ({item_info['x']}, {item_info['y']})")

            hr("6. 点击目标岗位")
            ix, iy = capture.llm_to_screen(item_info["x"], item_info["y"])
            pyautogui.click(ix, iy)
            print(f"  已点击 ({ix}, {iy})")
            time.sleep(2.0)

            hr("7. 切换后截图确认")
            coord_path3 = capture.screenshot_for_coord("detect")
            t0 = time.time()
            verify = await analyzer.check_recommend_position_filter(coord_path3, target)
            dt = time.time() - t0
            print(f"  耗时: {dt:.2f}s")
            print(f"  当前岗位: {verify.get('current_position')}")
            print(f"  是否匹配: {verify.get('matches')}")
            if verify.get("matches"):
                print("  切换成功!")
            else:
                print("  [WARN] 切换后仍不匹配，可能需要调整")
        else:
            print("  [WARN] 未在下拉列表中找到目标岗位")

    hr("完成（未点击打招呼）→ 切回原窗口")
    capture.switch_back()
    print("  完成。")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[中断] 尝试切回原窗口...")
        try:
            create_capture().switch_back()
        except Exception:
            pass
        sys.exit(1)
