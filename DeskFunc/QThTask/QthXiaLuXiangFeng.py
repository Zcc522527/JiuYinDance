"""
狭路相逢自动报名并退出
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.findXiaLuXiangFeng import XiaLuXiangFeng
from Utils.TaskbarFlash import stop_taskbar_flash
from Utils.loadResources import get_xia_lu_xiang_feng_setting


class XiaLuXiangFengQth(QThread):
    """
    狭路相逢自动报名退出线程
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    # 清任务栏闪黄的检查间隔(秒)：分片睡眠时每片结束后清一次
    FLASH_GUARD_INTERVAL: float = 0.1
    # 一段连续动作最多推进多少步 / 最多占用多久(秒)，防止卡在某个阶段霸占前台
    MAX_STEPS_PER_BURST: int = 200
    BURST_TIMEOUT: float = 6.0

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self.windows_handle_list = []
        self.task_opt = XiaLuXiangFeng(log_callback=self.sin_out.emit)
        self._count: int = 0
        self._fail_count: int = 0
        self._last_hwnd = None

    def stop_execute_init(self):
        """通知线程停止"""
        self.working = False

    def get_param(self, windows_handle_list: list):
        """初始化窗口列表"""
        self.working = True
        self.windows_handle_list = windows_handle_list
        self.task_opt.reset_state()  # 复位匹配流程状态

    def _step_sleep(self, delay: float):
        """带停止检查的睡眠"""
        if not self.working:
            return
        time.sleep(delay)

    def _quiet_flash(self, handles: list):
        """
        压掉任务栏按钮的闪黄。

        匹配成功、等玩家点"确认进入"时，游戏会让窗口请求前台/闪任务栏提醒玩家。
        窗口在后台时这个提醒会被系统拒绝，任务栏按钮就一直闪黄。
        脚本本来就会把确认框点掉，所以这里主动清掉，避免任务栏一直亮着。
        """
        for hwnd in handles:
            stop_taskbar_flash(hwnd)

    def _sleep_with_flash_guard(self, seconds: float, handles: list):
        """分片睡眠，间隙里清一次任务栏闪黄，等待读条时闪黄也不会挂太久"""
        end = time.time() + max(seconds, 0.0)
        while self.working:
            remain = end - time.time()
            if remain <= 0:
                break
            time.sleep(min(remain, self.FLASH_GUARD_INTERVAL))
            self._quiet_flash(handles)

    def _pick_burst_window(self, handles: list):
        """挑一个"有活要干"的窗口；两个都空闲就返回 None"""
        ready = [h for h in handles if not self.task_opt.is_waiting(h)]
        if not ready:
            return None
        # 轮转：上次服务过的窗口排到最后，避免总是同一个窗口先做
        start = handles.index(self._last_hwnd) + 1 if self._last_hwnd in handles else 0
        for k in range(len(handles)):
            cand = handles[(start + k) % len(handles)]
            if cand in ready:
                return cand
        return ready[0]

    def _run_burst(self, hwnd: int):
        """
        把一个窗口这一段连续动作一口气做完(我的战斗 -> 狭路相逢 -> 匹配战斗)，
        等它进入"等读条/等弹窗"状态再把前台让给另一个窗口。

        这样一次切屏能完成整段操作，而不是每点一下就切一次。
        """
        deadline = time.time() + self.BURST_TIMEOUT
        for _ in range(self.MAX_STEPS_PER_BURST):
            if not self.working:
                return
            result: str = self.task_opt.step(hwnd)
            self._report(result, hwnd)
            if result != "busy":
                return
            if self.task_opt.is_waiting(hwnd):
                return
            if time.time() >= deadline:
                return
            time.sleep(0.05)

    def _report(self, result: str, hwnd: int):
        """处理单步结果并累计计数"""
        if result == "done":
            self._count += 1
            self._fail_count = 0
            self.status_bar.emit(self._count)
            self.sin_out.emit(f"窗口:{hwnd} 完成第 {self._count} 轮")
        elif result == "failed":
            self._fail_count += 1
            self.sin_out.emit(f"窗口:{hwnd} 本轮未完成(连续失败 {self._fail_count} 次)，稍后重试")
            if self._fail_count >= 5:
                self.sin_out.emit("连续失败 5 次，可能是界面位置或素材不匹配，"
                                  "建议用「工具 → 素材工具（截模板 / 测匹配）」重新截取模板图。")

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)

        setting = get_xia_lu_xiang_feng_setting()
        step_delay: float = setting.get("step_delay", 0.30)
        before_delay: float = setting.get("click_before_delay", 0.05)
        after_delay: float = setting.get("click_after_delay", 0.12)

        self.task_opt.click_before_delay = before_delay
        self.task_opt.click_after_delay = after_delay

        if not self.task_opt.available:
            self.sin_out.emit(f"狭路相逢功能不可用，缺失素材: {self.task_opt.missing_pics}")
            self.sin_run_status.emit(False)
            self.mutex.unlock()
            return None

        self._count = 0
        self._fail_count = 0
        self._last_hwnd = None
        hwnd_count: int = len(self.windows_handle_list)
        if hwnd_count > 1:
            self.sin_out.emit(f"狭路相逢已启动，{hwnd_count} 个窗口交替执行"
                              f"（后台识别，只在确认弹窗/点按钮时切窗口）")
        else:
            self.sin_out.emit(f"狭路相逢已启动，档位: {setting.get('preset', '快速')}")

        idle_cap: float = max(step_delay, 0.5)   # 等待期最长睡这么久，保证停止响应及时

        while 1:
            if not self.working:
                break

            handles: list = list(self.windows_handle_list)
            if not handles:
                self._step_sleep(idle_cap)
                continue

            # 一次只服务一个窗口：把它这一段的连续动作做完，进入等读条/等弹窗再换人。
            # 识别是后台截图，不抢焦点；只有真正要点击时才会切前台。
            pick = self._pick_burst_window(handles)
            if pick is not None:
                self._run_burst(pick)
                self._last_hwnd = pick

            # 其它窗口只推进计时(等待阶段不碰屏幕)
            for hwnd in handles:
                if hwnd == pick or not self.working:
                    continue
                if self.task_opt.is_waiting(hwnd):
                    self._report(self.task_opt.step(hwnd), hwnd)

            # 睡到最近一个窗口需要动作的时刻：等读条/等弹窗期间不空转，也不切屏；
            # 睡眠分片进行，间隙里清掉"匹配成功"时游戏闪的任务栏黄灯。
            self._quiet_flash(handles)
            wake = min((self.task_opt.next_event_at(h) for h in handles), default=0.0)
            sleep_for = min(max(wake - time.time(), step_delay), idle_cap)
            self._sleep_with_flash_guard(sleep_for, handles)

        self.sin_out.emit("狭路相逢结束")
        self.sin_run_status.emit(False)
        self.mutex.unlock()
        return None
