"""
Windows 平台键盘模拟 — 中文用 pyperclip + Ctrl+V 粘贴
"""
import random
import time

import pyautogui
import pyperclip


class WindowsHumanKeyboard:
    """Windows 键盘模拟 — 中文用剪贴板粘贴"""

    def type_text(self, text: str):
        chunk_size = random.randint(50, 100)
        for i in range(0, len(text), chunk_size):
            chunk = text[i:i + chunk_size]
            pyperclip.copy(chunk)
            time.sleep(0.05)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(random.uniform(1.0, 1.5))

    def press_enter(self):
        time.sleep(random.uniform(0.1, 0.2))
        pyautogui.press("enter")
