"""
【新增 · 2026-07-20】MiniMax 未读列表提取的现场测试脚本。

用法：
    "c:/ProgramData/miniconda3/envs/agent_env/python.exe" backend/tools/test_minimax_scan.py

流程（脚本内自动完成，不需要额外传参）：
    1. 记住当前前台窗口
    2. 切到 BOSS 直聘窗口
    3. 3 秒读秒（给你调整界面的时间；如已就绪可等自动继续）
    4. 截图 → resize 到 1280×716 → 走 scan_page_llm（MiniMax）
    5. 把 MiniMax 原始返回 + 白名单过滤后名单打到终端
    6. 切回你原来的窗口

前置：
- .env 里已经配了 LLM_API_KEY / LLM_BASE_URL（中转站兼容 OpenAI 协议）
- settings.yaml 里 llm.scan_llm_model 已配置（默认 kimi-k2.6）
- **BOSS APP 必须先手动切到「未读」tab**（生产 prompt 假设当前视口是未读列表）

注意：本脚本**不做后端白名单过滤**，Kimi 抄回来什么就打印什么，方便你直观看到模型对
当前页的识别情况（漏字、错字、幻觉等一目了然）。主流程 scanner 仍会按 DB 岗位白名单
做 SequenceMatcher 过滤。
"""

import asyncio
import io
import sys
import time
from pathlib import Path

# UTF-8 输出（避免 Windows PowerShell 中文乱码）
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

# 让 src.* 可被 import
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from PIL import Image

from src.llm.client import LLMClient
from src.llm.prompts import SCROLL_PAGE_PROMPT
from src.perception.analyzer import ScreenAnalyzer
from src.perception.capture import create_capture
from src.utils.config_loader import load_config


def hr(title: str = ""):
    line = "=" * 80
    if title:
        print(f"\n{line}\n[ {title} ]\n{line}", flush=True)
    else:
        print(line, flush=True)


async def main():
    cfg = load_config()
    hr("配置")
    print(f"  scan_llm_model : {cfg.llm.scan_llm_model}")
    print(f"  platform       : {cfg.platform}")

    capture = create_capture()

    hr("1. 切到 BOSS 窗口")
    capture.activate_window()
    print("  已切到 BOSS。", flush=True)
    for i in (3, 2, 1):
        print(f"  {i} 秒后截图……", flush=True)
        time.sleep(1)

    hr("2. 截图")
    raw_path = capture.screenshot(stage="detect")
    print(f"  原图 : {raw_path}")

    hr("3. Resize 1280×716")
    p = Path(raw_path)
    coord_path = p.with_name(p.stem + "_coord.png")
    Image.open(raw_path).resize((1280, 716), Image.LANCZOS).save(coord_path)
    print(f"  处理 : {coord_path}")

    hr("4. 调用 Kimi（**生产 prompt · 需要先手动切到「未读」tab**，不做后端过滤）")
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)  # 只借用它的 _parse_json 做 JSON 修复
    t0 = time.time()
    raw = llm.analyze_image(str(coord_path), SCROLL_PAGE_PROMPT, model=cfg.llm.scan_llm_model)
    dt = time.time() - t0
    print(f"  耗时          : {dt:.2f}s")
    print(f"  Kimi 原始返回:")
    print(f"  {raw}")

    try:
        data = analyzer._parse_json(raw)
        entries = data.get("unread_candidates", []) or []
        is_end = data.get("is_end", False)
    except Exception as e:
        print(f"  [ERROR] JSON 解析失败: {e}")
        entries, is_end = [], False

    print(f"\n  is_end            : {is_end}")
    print(f"  candidates_count  : {len(entries)}")
    if entries:
        print("  Kimi 抄回来的全部条目（未过滤）:")
        for c in entries:
            print(f"    - {c}")
    else:
        print("  （空）")

    hr("5. 切回原来的窗口")
    capture.switch_back()
    print("  完成。")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[中断] 尝试切回原窗口……")
        try:
            create_capture().switch_back()
        except Exception:
            pass
        sys.exit(1)
