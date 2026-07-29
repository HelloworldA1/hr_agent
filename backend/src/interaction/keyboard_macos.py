import random
import subprocess
import time

import pyautogui


class MacHumanKeyboard:
    """macOS 键盘模拟 — 中文用 pbcopy + Cmd+V 粘贴"""

    def type_text(self, text: str):
        chunk_size = random.randint(50, 100)
        for i in range(0, len(text), chunk_size):
            chunk = text[i:i + chunk_size]
            subprocess.run(["pbcopy"], input=chunk.encode("utf-8"), check=True)
            time.sleep(0.05)
            pyautogui.hotkey("command", "v")
            time.sleep(random.uniform(0.4, 0.8))

    def press_enter(self):
        time.sleep(random.uniform(0.1, 0.2))
        pyautogui.press("enter")
