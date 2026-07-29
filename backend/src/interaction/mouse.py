import math
import random
import time

import pyautogui


def _bezier_curve(start, end, num_points=40):
    """生成贝塞尔曲线路径点（带 1-2 个随机控制点）"""
    sx, sy = start
    ex, ey = end
    dist = math.hypot(ex - sx, ey - sy)

    # 短距离用 1 个控制点，长距离用 2 个
    if dist < 200:
        # 二阶贝塞尔（1 个控制点）
        cx = (sx + ex) / 2 + random.uniform(-dist * 0.3, dist * 0.3)
        cy = (sy + ey) / 2 + random.uniform(-dist * 0.3, dist * 0.3)
        points = []
        for i in range(num_points):
            t = i / (num_points - 1)
            x = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * ex
            y = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * ey
            points.append((x, y))
    else:
        # 三阶贝塞尔（2 个控制点）
        cx1 = sx + (ex - sx) * random.uniform(0.2, 0.4) + random.uniform(-dist * 0.2, dist * 0.2)
        cy1 = sy + (ey - sy) * random.uniform(0.2, 0.4) + random.uniform(-dist * 0.2, dist * 0.2)
        cx2 = sx + (ex - sx) * random.uniform(0.6, 0.8) + random.uniform(-dist * 0.15, dist * 0.15)
        cy2 = sy + (ey - sy) * random.uniform(0.6, 0.8) + random.uniform(-dist * 0.15, dist * 0.15)
        points = []
        for i in range(num_points):
            t = i / (num_points - 1)
            x = (1-t)**3*sx + 3*(1-t)**2*t*cx1 + 3*(1-t)*t**2*cx2 + t**3*ex
            y = (1-t)**3*sy + 3*(1-t)**2*t*cy1 + 3*(1-t)*t**2*cy2 + t**3*ey
            points.append((x, y))

    return points


def _ease_out_quad(t):
    """缓出函数：快启动慢收尾"""
    return 1 - (1 - t) ** 2


class HumanMouse:
    """鼠标模拟 — 贝塞尔曲线轨迹 + 变速 + 随机偏移"""

    def move_to(self, x: int, y: int):
        current = pyautogui.position()
        self._move_along_curve(current, (x, y))

    def click_at(self, x: int, y: int):
        current = pyautogui.position()
        self._move_along_curve(current, (x, y))

        time.sleep(random.uniform(0.04, 0.1))
        pyautogui.click()
        time.sleep(random.uniform(0.08, 0.25))

    def right_click_at(self, x: int, y: int):
        current = pyautogui.position()
        self._move_along_curve(current, (x, y))

        time.sleep(random.uniform(0.04, 0.1))
        pyautogui.click(button='right')
        time.sleep(random.uniform(0.08, 0.25))

    def _move_along_curve(self, start, end):
        """沿贝塞尔曲线变速移动鼠标"""
        dist = math.hypot(end[0] - start[0], end[1] - start[1])
        if dist < 5:
            pyautogui.moveTo(end[0], end[1])
            return

        # 根据距离决定移动时长和采样点数
        duration = random.uniform(0.15, 0.35) + dist / 3000
        num_points = max(15, min(60, int(dist / 10)))
        points = _bezier_curve(start, end, num_points)

        # 变速移动：缓出（开始快，结尾慢）
        for i in range(1, len(points)):
            t = i / (len(points) - 1)
            eased = _ease_out_quad(t)
            # 前段快、后段慢的时间间隔
            segment_time = duration / len(points) * (2 - eased)
            px, py = int(points[i][0]), int(points[i][1])
            pyautogui.moveTo(px, py, _pause=False)
            time.sleep(max(0.003, segment_time))

        # 偶尔微过冲（20% 概率）
        if random.random() < 0.2 and dist > 50:
            overshoot_x = end[0] + random.randint(-4, 4)
            overshoot_y = end[1] + random.randint(-4, 4)
            pyautogui.moveTo(overshoot_x, overshoot_y, _pause=False)
            time.sleep(random.uniform(0.02, 0.05))
            pyautogui.moveTo(end[0], end[1], _pause=False)
