"""
自动开包拾取：按技能键打开包裹 → 找到“全部拾取”按钮 → 点击
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.commonOperations import CommonOperations
from Utils.FindWindowsImage import WindowsHandle
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostBoards
from Utils.loadResources import get_open_bag_setting


class OpenBagPickupQth(QThread):
    """
    自动开包裹并点击全部拾取
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self.windows_handle_list = []
        self.windows_opt = WindowsHandle()
        self.common_opt = CommonOperations()
        self._cached_point: dict = {}
        self._miss_count: dict = {}

    def stop_execute_init(self):
        """
        通知线程停止
        """
        self.working = False

    def get_param(self, windows_handle_list: list):
        """
        初始化窗口列表
        """
        self.working = True
        self.windows_handle_list = windows_handle_list
        self._cached_point.clear()
        self._miss_count.clear()

    def _press_key(self, hwnd: int, key: str):
        """
        激活窗口并按下开包技能键
        """
        if not self.windows_opt.activate_windows(hwnd):
            return False
        SetGhostBoards().click_press_and_release_by_key_name(key)
        return True

    def _step_sleep(self, delay: float):
        if not self.working:
            return
        time.sleep(delay)

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)

        setting = get_open_bag_setting()
        key: str = setting.get("open_bag_key", "F1")
        step_delay: float = setting.get("step_delay", 0.08)
        before_delay: float = setting.get("click_before_delay", 0.05)
        after_delay: float = setting.get("click_after_delay", 0.12)
        result_delay: float = setting.get("result_delay", 0.30)
        fast_mode: bool = setting.get("fast_mode", True)

        count: int = 0
        self.sin_out.emit(f"开包拾取已启动，开包键: {key}，档位: {setting.get('preset', '快速')}")

        while 1:
            if not self.working:
                break

            for hwnd in self.windows_handle_list:
                if not self.working:
                    break

                # 按技能键打开包裹
                if not self._press_key(hwnd, key):
                    continue
                self._step_sleep(step_delay)

                clicked: bool = False
                cached = self._cached_point.get(hwnd)

                # 快速模式：复用上一次识别到的按钮坐标直接点击
                if fast_mode and cached:
                    self.common_opt.mouse_click_pos(hwnd, cached, 0,
                                                    before_delay=before_delay,
                                                    after_delay=after_delay)
                    self._step_sleep(result_delay)
                    # 验证按钮是否已消失：若仍能找到，说明缓存坐标失效或本次未开出包裹
                    if self.common_opt.find_get_all_button(hwnd,
                                                             before_delay=before_delay,
                                                             after_delay=after_delay) is None:
                        count += 1
                        self.status_bar.emit(count)
                        clicked = True
                    else:
                        self._miss_count[hwnd] = self._miss_count.get(hwnd, 0) + 1
                        if self._miss_count[hwnd] >= 2:
                            self._cached_point.pop(hwnd, None)
                            self._miss_count[hwnd] = 0
                            self.sin_out.emit(f"窗口:{hwnd} 缓存坐标失效，下次重新识别")

                if not clicked:
                    # 完整识别并点击
                    pos = self.common_opt.find_get_all_button(hwnd,
                                                                 before_delay=before_delay,
                                                                 after_delay=after_delay)
                    if pos is not None:
                        count += 1
                        self.status_bar.emit(count)
                        if fast_mode:
                            self._cached_point[hwnd] = pos
                            self._miss_count[hwnd] = 0
                        self._step_sleep(result_delay)
                    else:
                        # 没有拾取按钮，稍作等待再继续
                        self._step_sleep(0.3)

        self.sin_out.emit("开包拾取结束")
        self.sin_run_status.emit(False)
        self.mutex.unlock()
        return None
