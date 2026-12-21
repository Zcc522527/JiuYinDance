# coding: utf-8
"""
鼠标连点任务线程

按住触发键期间按设定频率连续点击，松开即停。
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.findAutoClicker import AutoClickerOperator
from Utils.loadResources import get_auto_clicker_setting


class AutoClickerQth(QThread):
    """
    鼠标连点
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    # 每注入多少次点击，做一次物理状态静默校验
    SILENT_CHECK_EVERY: int = 10

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self.windows_handle_list = []
        self.task_opt = AutoClickerOperator(log_callback=self.sin_out.emit)

    def stop_execute_init(self):
        """通知线程停止"""
        self.working = False

    def get_param(self, windows_handle_list: list):
        """初始化窗口列表"""
        self.working = True
        self.windows_handle_list = windows_handle_list

    def _sleep_check(self, seconds: float):
        """带停止检查的等待"""
        if not self.working:
            return
        if seconds > 0:
            time.sleep(seconds)

    @staticmethod
    def _activate(hwnd: int) -> bool:
        """激活游戏窗口"""
        from Utils.FindWindowsImage import WindowsHandle
        try:
            return WindowsHandle.activate_windows(hwnd)
        except Exception:
            return False

    @staticmethod
    def _button_cn(name: str) -> str:
        return {"left": "左键", "right": "右键", "middle": "中键"}.get(name, name)

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)

        setting: dict = get_auto_clicker_setting()
        trigger_type: str = setting.get("trigger_type", "mouse")
        trigger_button: str = setting.get("trigger_button", "left")
        trigger_key: str = setting.get("trigger_key", "F8")
        click_button: str = setting.get("click_button", "left")
        click_hold: float = float(setting.get("click_hold", 0.05))
        frequency: float = max(float(setting.get("frequency", 10.0)), 1.0)
        max_duration: float = float(setting.get("max_duration", 0.0))
        total_limit: int = int(setting.get("total_limit", 0))
        start_delay: float = float(setting.get("start_delay", 3.0))
        mode: str = str(setting.get("mode", "hold")).lower()
        if mode not in ("hold", "toggle", "auto"):
            mode = "hold"
        interval: float = 1.0 / frequency

        # 切换模式下，如果触发键就是正在连点的那个键，每次注入的点击都会被当成
        # "再按一下"，连点会自己把自己关掉。这种配置直接退回按住模式，
        # 宁可功能弱一点，也不能让它反复自我开关。
        # 全自动模式不用触发键，不涉及这个问题。
        if mode == "toggle" and trigger_type == "mouse" and trigger_button == click_button:
            mode = "hold"
            self.sin_out.emit("切换模式下触发键不能与点击键相同，已自动改用按住模式")

        trigger_desc = (self._button_cn(trigger_button) if trigger_type == "mouse"
                        else f"键盘 {trigger_key}")
        if mode == "auto":
            mode_desc = "全自动，不需要按任何键"
            head = f"鼠标连点：全自动连续{self._button_cn(click_button)}"
        elif mode == "toggle":
            mode_desc = "按一下开始连点，再按一下停止"
            head = f"鼠标连点：{trigger_desc} → 连续{self._button_cn(click_button)}"
        else:
            mode_desc = "按住连点，松开即停"
            head = f"鼠标连点：{trigger_desc} → 连续{self._button_cn(click_button)}"
        self.sin_out.emit(f"{head}，频率 {frequency:.0f} 次/秒，{mode_desc}")

        # 先把游戏窗口激活到前台，否则点击会打到其它窗口上
        for _hwnd in self.windows_handle_list:
            if not self.working:
                break
            if self._activate(_hwnd):
                self.sin_out.emit(f"窗口:{_hwnd} 已激活")
            else:
                self.sin_out.emit(f"窗口:{_hwnd} 激活失败，点击可能发不到游戏里")
        if trigger_type == "mouse" and trigger_button == click_button and mode == "hold":
            self.sin_out.emit("提示：触发键与点击键相同，松手后最多会多打几次点击（属正常保护机制）")
        self.sin_out.emit(f"任务 {start_delay:.0f} 秒后开始…")
        self._sleep_check(start_delay)
        if not self.working:
            self.sin_out.emit("鼠标连点已取消")
            self.sin_run_status.emit(False)
            self.mutex.unlock()
            return None

        monitor = self.task_opt.build_monitor(trigger_type, trigger_button, trigger_key, mode)
        if mode == "auto":
            self.sin_out.emit("全自动连点已启动，按「停止执行」或鼠标中键结束"
                              "（WASD 等键盘操作不受影响）")
        elif mode == "toggle":
            self.sin_out.emit("鼠标连点已就绪，按一下触发键开始，再按一下停止")
        else:
            self.sin_out.emit("鼠标连点已就绪，按住触发键开始连点")

        total_clicks: int = 0
        round_clicks: int = 0
        round_start: float = 0.0
        was_clicking: bool = False
        next_tick: float = 0.0
        fail_streak: int = 0

        while self.working:
            if not monitor.is_active():
                if was_clicking:
                    self.sin_out.emit(f"{'已停止连点' if mode == 'toggle' else '已松开'}，"
                                      f"本轮共点击 {round_clicks} 次")
                    was_clicking = False
                    round_clicks = 0
                self._sleep_check(0.02)
                continue

            # 本轮刚开始
            if not was_clicking:
                was_clicking = True
                round_start = time.time()
                next_tick = time.time()
                if mode == "auto":
                    self.sin_out.emit("开始连点")
                elif mode == "toggle":
                    self.sin_out.emit("已开启连点")
                else:
                    self.sin_out.emit("检测到按住，开始连点")

            # 时长上限
            if 0 < max_duration < time.time() - round_start:
                if mode == "auto":
                    # 全自动模式没有"下一轮"，到点就是任务结束
                    self.sin_out.emit(f"已达到连点时长上限 {max_duration:.1f} 秒，任务结束")
                    break
                if mode == "toggle":
                    self.sin_out.emit(f"达到单次连点上限 {max_duration:.1f} 秒，已自动停止，"
                                      f"再按一次可继续")
                else:
                    self.sin_out.emit(f"达到单次连点上限 {max_duration:.1f} 秒，本轮停止"
                                      f"（需松开后重新按住）")
                monitor.force_release()
                was_clicking = False
                round_clicks = 0
                self._sleep_check(0.25)
                continue

            if self.task_opt.inject_click(click_button, click_hold):
                fail_streak = 0
                total_clicks += 1
                round_clicks += 1
                self.status_bar.emit(total_clicks)
            else:
                # 驱动异常导致点击失败。连续失败就直接收工并说清楚原因，
                # 别让用户看着"任务在跑但游戏一点反应都没有"
                fail_streak += 1
                if fail_streak >= 20:
                    self.sin_out.emit("连续 20 次点击都失败，任务已停止。\n"
                                      "请依次检查：1) 幽灵键鼠设备是否插好、程序里是否显示加载成功；"
                                      "2) 游戏窗口是否被最小化或被别的窗口挡住；"
                                      "3) 选中的游戏窗口是否已被关闭")
                    break
                was_clicking = False
                round_clicks = 0
                self._sleep_check(max(interval, 0.2))
                continue

            if 0 < total_limit <= total_clicks:
                self.sin_out.emit(f"已达到总点击上限 {total_limit} 次，任务结束")
                break

            # 松手校验只对按住模式有意义：切换模式没有"物理按住"这回事，
            # 那 80ms 的停顿只会让连点一顿一顿的
            if mode == "hold" and round_clicks % self.SILENT_CHECK_EVERY == 0:
                time.sleep(self.task_opt.SILENT_GAP)
                if not monitor.physical_state():
                    monitor.force_release()
                    self.sin_out.emit(f"已松开，本轮共点击 {round_clicks} 次")
                    was_clicking = False
                    round_clicks = 0
                    continue

            # 按固定节拍补到下一次点击：click_hold 已经花掉了一部分时间，
            # 如果这里再睡满一个 interval，实际频率是 1/(hold+interval)——
            # 设 10 次/秒、hold 0.05s 时只能跑到 6.7 次/秒
            next_tick += interval
            gap: float = next_tick - time.time()
            if gap > 0:
                self._sleep_check(gap)
            else:
                next_tick = time.time()  # 落后太多就不补课，重新对齐节拍

        monitor.stop()
        self.task_opt.release_all()
        self.sin_out.emit(f"鼠标连点结束，累计点击 {total_clicks} 次")
        self.sin_run_status.emit(False)
        self.mutex.unlock()
        return None
