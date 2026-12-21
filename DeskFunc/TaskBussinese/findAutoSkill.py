"""
自动释放技能：按键操作与鼠标坐标处理

按键走幽灵驱动的硬件级模拟(与游戏内按键一致),鼠标坐标参考"农夫种植"的做法:
用 SetGhostMouse().get_mouse_x_y() 读取屏幕坐标,move_mouse_to() 回放。
"""
import time

from Utils.FindWindowsImage import WindowsHandle
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostBoards, SetGhostMouse


class AutoSkillOperator:
    """自动释放技能的操作封装"""

    def __init__(self, log_callback=None):
        self.windows_opt = WindowsHandle()
        self.boards = SetGhostBoards()
        self.mouse = SetGhostMouse()
        self.log = log_callback if log_callback is not None else (lambda msg: None)

    # ------------------------------------------------------------------ 键盘

    def press_key(self, key_name: str, hold_time: float = 0.05) -> bool:
        """
        按下并释放一个按键
        :param key_name: 按键名,例如 1、2、q、f1、tab
        :param hold_time: 按住时长(秒),0 表示使用驱动的默认按下释放
        """
        if not key_name:
            return False
        try:
            if hold_time > 0:
                self.boards.click_press_and_release_by_key_name_hold_time(str(key_name), hold_time)
            else:
                self.boards.click_press_and_release_by_key_name(str(key_name))
            return True
        except Exception as e:
            self.log(f"按键失败: {key_name} ({e})")
            return False

    def release_all_key(self):
        """释放所有按键,避免异常退出时按键卡住"""
        try:
            self.boards.release_all_key()
        except Exception:
            pass

    # ------------------------------------------------------------------ 鼠标

    def get_mouse_pos(self) -> tuple:
        """
        读取当前鼠标的屏幕坐标
        :return: (x, y), 读取失败返回 (-1, -1)
        """
        try:
            x, y = self.mouse.get_mouse_x_y()
            if x < 0 or y < 0:
                return (-1, -1)
            return (int(x), int(y))
        except Exception:
            return (-1, -1)

    def move_mouse_to(self, pos: tuple) -> bool:
        """移动鼠标到指定屏幕坐标"""
        try:
            return self.mouse.move_mouse_to(int(pos[0]), int(pos[1]))
        except Exception:
            return False

    def click_left(self) -> bool:
        """左键单击"""
        try:
            return self.mouse.click_mouse_left_button()
        except Exception:
            return False

    # ------------------------------------------------------------------ 窗口

    def activate(self, hwnd: int) -> bool:
        """激活游戏窗口,保证按键能被游戏接收"""
        try:
            return self.windows_opt.activate_windows(hwnd)
        except Exception:
            return False

    @staticmethod
    def sleep(seconds: float):
        if seconds > 0:
            time.sleep(seconds)
