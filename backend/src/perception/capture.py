"""
桌面截图模块 — 根据 platform 配置分发到 macOS / Windows 实现。

对外暴露:
  - DesktopCapture: 类型别名（实际为 Mac 或 Windows 实现类实例）
  - create_capture(): 工厂函数
"""
from __future__ import annotations

from src.utils.config_loader import load_config


def create_capture():
    """根据 platform 配置创建对应平台的截图实例"""
    config = load_config()
    if config.platform == "windows":
        from src.perception.capture_windows import WindowsDesktopCapture
        return WindowsDesktopCapture()
    else:
        from src.perception.capture_macos import MacDesktopCapture
        return MacDesktopCapture()


# 为兼容现有 import（from src.perception.capture import DesktopCapture）
# 保留 DesktopCapture 名称指向工厂函数返回类型
# 使用方应改为 create_capture()，但旧代码 DesktopCapture() 仍可工作
class DesktopCapture:
    """兼容包装：实例化时自动根据平台返回对应实现"""

    def __new__(cls, *args, **kwargs):
        return create_capture()
