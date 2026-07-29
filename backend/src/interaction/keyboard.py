"""
键盘模块 — 根据 platform 配置分发到 macOS / Windows 实现。
"""
from src.utils.config_loader import load_config


def create_keyboard():
    """根据 platform 配置创建对应平台的键盘实例"""
    config = load_config()
    if config.platform == "windows":
        from src.interaction.keyboard_windows import WindowsHumanKeyboard
        return WindowsHumanKeyboard()
    else:
        from src.interaction.keyboard_macos import MacHumanKeyboard
        return MacHumanKeyboard()


class HumanKeyboard:
    """兼容包装：实例化时自动根据平台返回对应实现"""

    def __new__(cls, *args, **kwargs):
        return create_keyboard()
