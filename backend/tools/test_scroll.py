"""
测试脚本：时间选择器滚动量测试
使用方法：
1. 打开 BOSS 直聘，进入约面试弹窗的时间选择器界面
2. 把鼠标手动放到时间列表上
3. 运行此脚本：python tools/test_scroll.py
4. 5 秒后会在当前鼠标位置执行一次 scroll(-80)，观察滚动了多少
"""
import time
import pyautogui

print("=== 测试时间选择器滚动量 ===")
print("请把鼠标放到时间选择器列表上")
print("5 秒后执行 scroll(-80)...\n")
time.sleep(5)

pos = pyautogui.position()
print(f"当前鼠标位置: ({pos.x}, {pos.y})")
print("执行 scroll(-80)...")
pyautogui.scroll(-160, x=pos.x, y=pos.y)
print("完成，请观察滚动了多少。")
