"""
运行时上下文 — 存放 node 执行所需的依赖（navigator, db pool）

agent.py 启动时调用 init_runtime() 注入依赖，
nodes.py 中通过 get_navigator() / get_pool() 获取。
"""

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from src.interaction.navigator import BossNavigator

_navigator: "BossNavigator | None" = None
_heartbeat_updater: Callable[[], None] | None = None


def init_runtime(navigator: "BossNavigator"):
    global _navigator
    _navigator = navigator


def get_navigator() -> "BossNavigator":
    if _navigator is None:
        raise RuntimeError("runtime 未初始化，请先调用 init_runtime()")
    return _navigator


def register_heartbeat_updater(fn: Callable[[], None]):
    """由 agent.py 注册心跳更新函数（内部会更新 _last_heartbeat）。"""
    global _heartbeat_updater
    _heartbeat_updater = fn


def push_heartbeat():
    """由 navigator/nodes 在长耗时操作的中间步骤主动调用，防止看门狗误杀。"""
    if _heartbeat_updater is not None:
        _heartbeat_updater()
