"""
未读列表 OCR 提取诊断脚本。

用途：跑一次真实扫描（reset_to_unread + 截图 + OCR + 4 层策略提取），
     把**每一步的原始输入输出**都打印到控制台并写到 UTF-8 文件，
     方便定位是哪一层漏检了候选人。

前提：
  1. BOSS 直聘客户端已打开
  2. 你已经在"消息"tab（脚本会 reset_to_unread 强刷到未读列表）
  3. Windows 平台

用法（从 backend 目录）：
  python -m tools.diag_scan_candidates

输出：
  - 控制台实时打印（可能因 PowerShell 编码问题看到部分乱码，别在意）
  - 同时写到 `diag_output.txt`（严格 UTF-8，无 BOM）—— 用 VSCode 或 Notepad++ 打开

不要用 PowerShell 的 `>` 重定向！PowerShell 会把输出转 UTF-16 LE，中文全乱。
直接跑就好，脚本自己会写文件。
"""

import asyncio
import ctypes
import io
import re
import sys
import time as _time
from pathlib import Path

# 强制把 stdout / stderr 转成 UTF-8，避免 Windows GBK 编码报错 UnicodeEncodeError
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", line_buffering=True)
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

import pyautogui

if sys.platform != "win32":
    print("仅支持 Windows")
    sys.exit(1)

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

pyautogui.FAILSAFE = False


UI_KEYWORDS_1 = ["全部", "未读", "批量", "消息", "沟通", "搜索", "职位", "道具",
                 "更多", "账号", "权益", "BOSS", "直聘", "新招呼", "已约面"]
UI_KEYWORDS_2 = UI_KEYWORDS_1 + ["还招吗"]


# 输出文件（跟 backend 目录同级，方便找）
_OUTPUT_FILE = Path(__file__).parent.parent / "diag_output.txt"
_output_fh = open(_OUTPUT_FILE, "w", encoding="utf-8")


def print_both(*args, **kwargs):
    """同时输出到控制台和文件（文件严格 UTF-8）"""
    print(*args, **kwargs)
    # 复制一份写到文件
    kwargs_for_file = {k: v for k, v in kwargs.items() if k != "file"}
    print(*args, file=_output_fh, **kwargs_for_file)


def print_section(title: str):
    print_both()
    print_both("=" * 70)
    print_both(f"  {title}")
    print_both("=" * 70)


async def main() -> int:
    print_section("初始化")

    import aiomysql
    from src.db.database import get_pool, close_pool
    from src.perception.capture_windows import WindowsDesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.perception.ocr import ocr_screenshot_with_boxes
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.graph.runtime import init_runtime
    from PIL import Image

    pool = await get_pool()

    try:
        cap = WindowsDesktopCapture()
        llm = LLMClient()
        analyzer = ScreenAnalyzer(llm)
        mouse = HumanMouse()
        keyboard = HumanKeyboard()
        nav = BossNavigator(cap, analyzer, mouse, keyboard)
        init_runtime(nav)

        window = cap.find_window()
        if not window:
            print_both("❌ 未找到 BOSS 直聘窗口")
            return 1
        print_both(f"BOSS 窗口: {window['width']}x{window['height']}")
        cap.activate_window()
        _time.sleep(1.0)

        print_both("请确认 BOSS 已经在'消息'tab，5s 后开始 reset_to_unread + 截图")
        for i in range(5, 0, -1):
            print_both(f"  {i}s ...", end="\r")
            _time.sleep(1)
        print_both(" " * 30)

        # 强刷未读
        await nav.reset_to_unread()
        await asyncio.sleep(1.0)

        # 截图（跟 scanner.py 一样，保存到 data/screenshots/detect/diag_TIMESTAMP.png）
        from datetime import datetime
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        screenshot_path = cap.screenshot("detect")
        print_both()
        print_both(f"截图保存: {screenshot_path}")

        img = Image.open(screenshot_path)
        img_width = img.width
        img_height = img.height
        list_x_max = int(img_width * 0.35)
        print_both(f"图片尺寸: {img_width}x{img_height}, 左侧列表 x < {list_x_max}")

        # ---------- Section 1: 全部 OCR items ----------
        print_section("Section 1  >>  OCR 原始输出（全部文字块）")
        loop = asyncio.get_event_loop()
        ocr_items = await loop.run_in_executor(None, ocr_screenshot_with_boxes, screenshot_path)
        print_both(f"OCR 共识别 {len(ocr_items)} 个文字块")
        print_both()
        print_both(f"{'idx':>4} {'x':>5} {'y':>5} {'conf':>6}  text")
        print_both("-" * 70)
        for i, it in enumerate(ocr_items):
            conf = it.get("confidence", 0)
            print_both(f"{i:>4} {it['center_x']:>5} {it['center_y']:>5} {conf:>6.2f}  {it['text']!r}")

        # ---------- Section 2: 左侧区域过滤 ----------
        print_section("Section 2  >>  过滤到左侧列表区域（x < 35% 宽度）")
        left_items = []
        for item in ocr_items:
            text = item["text"].strip()
            if item["center_x"] > list_x_max:
                continue
            if "没有更多" in text:
                print_both(f"  [跳过] '没有更多' 标记 y={item['center_y']}")
                continue
            left_items.append(item)

        print_both(f"左侧区域共 {len(left_items)} 个 items")
        print_both()
        print_both(f"{'idx':>4} {'x':>5} {'y':>5}  text")
        print_both("-" * 70)
        for i, it in enumerate(left_items):
            print_both(f"{i:>4} {it['center_x']:>5} {it['center_y']:>5}  {it['text']!r}")

        # ---------- Section 3: 数据库活跃岗位 ----------
        print_section("Section 3  >>  数据库活跃岗位列表（策略 0 用）")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT title FROM jd_positions WHERE is_active = 1")
                rows = await cur.fetchall()
        active_positions = [r["title"] for r in rows] if rows else []
        sorted_positions = sorted(active_positions, key=lambda p: -len(p))
        print_both(f"活跃岗位（按长度降序）: {sorted_positions}")

        # ---------- Section 4: 策略 0/1/1.5 逐 item 分析 ----------
        print_section("Section 4  >>  逐 item 尝试策略 0 / 1 / 1.5")
        candidates = []
        matched_indices = set()

        for idx, item in enumerate(left_items):
            text = item["text"].strip()
            print_both(f"\n[item {idx}] text={text!r}  y={item['center_y']}")

            # UI 关键词过滤
            hit_ui = [kw for kw in UI_KEYWORDS_1 if kw in text]
            if hit_ui:
                print_both(f"  [X] UI 关键词命中 {hit_ui} -> 跳过")
                continue

            # 策略 0：岗位后缀锚点
            compact = text.replace(" ", "").replace("\t", "")
            strategy0_hit = False
            for pos in sorted_positions:
                if compact.endswith(pos):
                    name = compact[: -len(pos)].strip()
                    is_valid_len = 2 <= len(name) <= 6
                    is_all_zh = all('一' <= c <= '鿿' for c in name)
                    if is_valid_len and is_all_zh:
                        candidates.append(f"{name}_{pos}")
                        matched_indices.add(idx)
                        strategy0_hit = True
                        print_both(f"  [OK] 策略 0 命中: 岗位后缀={pos!r}, name={name!r} -> {name}_{pos}")
                        break
                    else:
                        reasons = []
                        if not is_valid_len:
                            reasons.append(f"长度 {len(name)} 不在 [2,6]")
                        if not is_all_zh:
                            reasons.append("含非中文字符")
                        print_both(f"  [X] 策略 0: 岗位后缀 {pos!r} 命中但姓名 {name!r} 不合格（{', '.join(reasons)}）")
            if strategy0_hit:
                continue

            # 策略 1：按空格切分
            parts = text.split()
            if len(parts) >= 2:
                name = parts[0]
                position = " ".join(parts[1:])
                if len(name) >= 2 and len(position) >= 2:
                    candidates.append(f"{name}_{position}")
                    matched_indices.add(idx)
                    print_both(f"  [OK] 策略 1 (split) 命中: name={name!r}, position={position!r}")
                    continue
                else:
                    print_both(f"  [X] 策略 1 (split): name={name!r}, position={position!r} 长度不足")

            # 策略 1.5：无空格贪婪正则
            m = re.match(r'^([一-鿿]{2,4})(AI.+|[一-鿿].{2,})$', text)
            if m:
                name = m.group(1)
                position = m.group(2)
                if len(position) >= 2:
                    candidates.append(f"{name}_{position}")
                    matched_indices.add(idx)
                    print_both(f"  [OK] 策略 1.5 (regex) 命中: name={name!r}, position={position!r}")
                    continue
            else:
                print_both(f"  [X] 策略 1.5 (regex) 未匹配")

            print_both(f"  [!] 三个策略都没命中，等策略 2 兜底")

        # ---------- Section 5: 策略 2 相邻 box 拼接 ----------
        print_section("Section 5  >>  策略 2（相邻 box 拼接）扫描剩余 items")
        unmatched = [(i, it) for i, it in enumerate(left_items) if i not in matched_indices]
        print_both(f"剩余未匹配 items: {len(unmatched)}")

        for idx, item in unmatched:
            text = item["text"].strip()
            print_both(f"\n[item {idx}] text={text!r}  y={item['center_y']}  x={item['center_x']}")

            if not (2 <= len(text) <= 4):
                print_both(f"  [X] 长度 {len(text)} 不在 [2,4]，非姓名候选")
                continue
            hit_ui = [kw for kw in UI_KEYWORDS_2 if kw in text]
            if hit_ui:
                print_both(f"  [X] UI 关键词命中 {hit_ui}")
                continue
            if not all('一' <= c <= '鿿' for c in text):
                print_both(f"  [X] 含非中文字符")
                continue

            print_both(f"  -> 视为姓名候选，向后找邻居 (y_diff<20, x_after)...")
            matched = False
            for idx2, item2 in enumerate(left_items):
                if idx2 == idx or idx2 in matched_indices:
                    continue
                text2 = item2["text"].strip()
                y_diff = abs(item["center_y"] - item2["center_y"])
                x_after = item2["center_x"] > item["center_x"]

                if y_diff < 20 and x_after and len(text2) >= 2:
                    is_zh_or_ai = any('一' <= c <= '鿿' for c in text2) or "AI" in text2
                    if is_zh_or_ai:
                        candidates.append(f"{text}_{text2}")
                        matched_indices.add(idx)
                        matched_indices.add(idx2)
                        print_both(f"    [OK] 命中: 邻居 idx2={idx2} text={text2!r} y_diff={y_diff} -> {text}_{text2}")
                        matched = True
                        break
                    else:
                        print_both(f"    - idx2={idx2} text={text2!r}: 非中文非AI")
                elif y_diff < 20 and x_after:
                    print_both(f"    - idx2={idx2} text={text2!r}: 长度 {len(text2)} < 2")
                elif y_diff < 50:  # 只打印比较接近的 y 距离
                    reasons = []
                    if y_diff >= 20:
                        reasons.append(f"y_diff={y_diff} >= 20")
                    if not x_after:
                        reasons.append(f"x2={item2['center_x']} 不在 x1={item['center_x']} 右边")
                    if reasons:
                        print_both(f"    - idx2={idx2} text={text2!r}: {', '.join(reasons)}")

            if not matched:
                print_both(f"  [!] 没找到匹配的邻居")

        # ---------- Section 6: 岗位子串校验 ----------
        print_section("Section 6  >>  岗位子串校验（保留 title 匹配 active_positions 的）")
        print_both(f"提取出的候选人（校验前）共 {len(candidates)} 位:")
        for c in candidates:
            print_both(f"  - {c}")

        if active_positions:
            from difflib import SequenceMatcher
            SIMILARITY_THRESHOLD = 0.85
            validated = []
            for c in candidates:
                parts = c.split("_", 1)
                if len(parts) != 2:
                    continue
                position = parts[1]
                matched_position = None
                match_reason = None
                for ap in active_positions:
                    if position in ap or ap in position:
                        matched_position = ap
                        match_reason = "substring"
                        break
                    ratio = SequenceMatcher(None, position, ap).ratio()
                    if ratio >= SIMILARITY_THRESHOLD:
                        matched_position = ap
                        match_reason = f"fuzzy ratio={ratio:.3f}"
                        break
                if matched_position:
                    name = parts[0]
                    normalized = f"{name}_{matched_position}"
                    print_both(f"  [OK] {c}  (岗位='{position}', 命中 DB '{matched_position}' via {match_reason}) -> {normalized}")
                    validated.append(normalized)
                else:
                    print_both(f"  [X] {c}  (岗位='{position}', 数据库无匹配)")
            candidates = validated

        print_both()
        print_both(f"** 最终候选人列表（{len(candidates)} 位）:")
        for c in candidates:
            print_both(f"  - {c}")

        # ---------- Section 7: 提示 ----------
        print_section("Section 7  >>  诊断辅助")
        print_both(f"截图路径:  {screenshot_path}")
        print_both()
        print_both(f"排查建议：")
        print_both(f"  1. 打开截图，数一下界面上未读候选人有多少位")
        print_both(f"  2. 对比 Section 6 的最终候选人列表，看漏了谁")
        print_both(f"  3. 用漏的那个姓名 grep Section 1 的 OCR 输出，看 OCR 是否识别到了")
        print_both(f"       -- 没识别 -> PaddleOCR 漏检（截图有问题 or 姓名字体特殊）")
        print_both(f"       -- 识别到但在 Section 2 被过滤 -> 位置不在左侧 x<35% 区域，需扩大范围")
        print_both(f"       -- 识别到但 Section 4/5 没命中 -> 策略需要加逻辑")

    finally:
        try:
            await close_pool()
        except Exception:
            pass
        try:
            _output_fh.flush()
            _output_fh.close()
        except Exception:
            pass
        # 提示用户输出文件位置
        print(f"\n[输出已写入] {_OUTPUT_FILE.resolve()}")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
