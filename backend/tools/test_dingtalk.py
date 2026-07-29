"""
钉钉集成快速验证脚本。

用法（从 backend 目录）：
    python -m tools.test_dingtalk                    # 发普通 text 测试消息（不 @ 人）
    python -m tools.test_dingtalk --at 手机号         # 发 markdown 测试消息，@ 指定手机号
    python -m tools.test_dingtalk --at 手机号1 手机号2 # @ 多人
    python -m tools.test_dingtalk --warning          # 模拟一条"面试卡片失败"告警（用 settings.yaml 里配置的 mentions.interview_card_failed）
    python -m tools.test_dingtalk --confirmed        # 模拟一条"面试已确认"通知（用 mentions.interview_confirmed）

依赖：.env 里已配置好 DINGTALK_WEBHOOK_URL 和 DINGTALK_SECRET。

⚠️ 关于 @ 是否生效的 3 个前提：
1. 手机号必须是钉钉注册手机号
2. 该手机号必须在当前群里（是群成员）
3. 消息正文里必须出现 @手机号 字符串（脚本会自动追加，这一点已处理）
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

_backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend_dir))

load_dotenv(_backend_dir / ".env")


async def send_plain(client) -> bool:
    from src.notify.messages import build_test_message
    print("→ 发送普通 text 测试消息（不 @ 人）")
    return await client.send(build_test_message())


async def send_at(client, mobiles: list[str]) -> bool:
    from src.notify.messages import _markdown
    text = (
        "### 📢 @ 人功能测试\n\n"
        f"这是从 `test_dingtalk.py --at` 发送的测试消息。\n\n"
        f"预期：被 @ 的人收到通知红点、消息高亮。\n\n"
        f"如果看到这条但没被 @ 到，检查：\n"
        f"1. 你的钉钉注册手机号是否是 `{mobiles[0]}`\n"
        f"2. 你是否是当前群成员\n"
        f"3. 消息正文末尾是否有 `@手机号` 字符串（应该有，脚本自动添加）"
    )
    print(f"→ 发送 markdown 测试消息，@ 手机号: {mobiles}")
    return await client.send(_markdown("@ 人功能测试", text, mobiles))


async def send_warning(client) -> bool:
    """模拟一条"面试卡片失败"告警，使用 settings.yaml 里的 mentions.interview_card_failed"""
    from src.notify.dispatcher import notify_event
    print("→ 走完整 notify_event 通道，模拟 warning_interview_card_failed 事件")
    print("  （@ 手机号读取自 settings.yaml: dingtalk.mentions.interview_card_failed）")
    await notify_event("warning_interview_card_failed", {
        "candidate": "测试候选人-张三",
        "position": "测试岗位-Python 后端",
        "slot": ("2026-07-15", "14:00", "15:00"),
        "interviewer": "测试面试官-王经理",
        "reason": f"[测试] 这是 test_dingtalk.py --warning 发出的模拟告警 @ {datetime.now().strftime('%H:%M:%S')}",
    })
    return True  # notify_event 内部不抛异常，无法判断成功


async def send_confirmed(client) -> bool:
    """模拟一条"面试已确认"通知，使用 mentions.interview_confirmed"""
    from src.notify.dispatcher import notify_event
    print("→ 走完整 notify_event 通道，模拟 interview_confirmed 事件")
    print("  （@ 手机号读取自 settings.yaml: dingtalk.mentions.interview_confirmed）")
    await notify_event("interview_confirmed", {
        "candidate": "测试候选人-李四",
        "candidate_id": 999999,  # 测试用假 ID，方便去重不影响真实业务
        "position": "测试岗位-前端",
        "interview_time": "2026-07-15 14:00",
        "interviewer": "测试面试官-陈总监",
    })
    return True


async def main() -> int:
    parser = argparse.ArgumentParser(description="钉钉集成验证脚本")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--at", nargs="+", metavar="MOBILE", help="发 markdown 消息并 @ 指定手机号")
    group.add_argument("--warning", action="store_true", help="模拟一条面试卡片失败告警（用 yaml 里 mentions.interview_card_failed）")
    group.add_argument("--confirmed", action="store_true", help="模拟一条面试已确认通知（用 yaml 里 mentions.interview_confirmed）")
    args = parser.parse_args()

    url = os.environ.get("DINGTALK_WEBHOOK_URL", "").strip()
    secret = os.environ.get("DINGTALK_SECRET", "").strip()

    if not url:
        print("❌ 未在 .env 中检测到 DINGTALK_WEBHOOK_URL（是否忘了取消注释？）")
        return 1
    if not secret:
        print("❌ 未在 .env 中检测到 DINGTALK_SECRET（是否忘了取消注释？）")
        return 1

    print(f"→ Webhook URL: {url[:60]}...")
    print(f"→ Secret:      {secret[:6]}...(len={len(secret)})")

    from src.notify.dingtalk import DingTalkClient
    client = DingTalkClient(url, secret)

    if args.at:
        ok = await send_at(client, args.at)
    elif args.warning:
        ok = await send_warning(client)
    elif args.confirmed:
        ok = await send_confirmed(client)
    else:
        ok = await send_plain(client)

    if ok:
        print("✅ 发送流程完成，请到钉钉群检查是否收到 + 是否 @ 到人")
        return 0
    else:
        print("❌ 发送失败，请查看上方日志（常见：URL/Secret 错、机器人未启用加签、时钟不同步）")
        return 2


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
