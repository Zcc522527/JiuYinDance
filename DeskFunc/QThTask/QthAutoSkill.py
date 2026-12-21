# coding: utf-8
"""
自动释放技能任务线程

每轮流程:
  1. (可选)回到启动时的鼠标坐标,并可左键点击一下选中目标
  2. (可选)按切换目标键(Tab)换目标
  3. 依次释放技能按键序列
  4. 等待轮间隔后进入下一轮
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.findAutoSkill import AutoSkillOperator
from Utils.loadResources import get_auto_skill_setting


class AutoSkillQth(QThread):
    """
    自动释放技能
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self.windows_handle_list = []
        self.task_opt = AutoSkillOperator(log_callback=self.sin_out.emit)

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

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)

        setting: dict = get_auto_skill_setting()
        skill_keys: list = setting.get("skill_keys") or []
        skill_interval: float = setting.get("skill_interval", 0.60)
        key_hold: float = setting.get("key_hold", 0.05)
        round_interval: float = setting.get("round_interval", 1.00)
        use_tab: bool = setting.get("use_tab", False)
        tab_key: str = setting.get("tab_key", "Tab")
        tab_every: int = max(int(setting.get("tab_every_rounds", 1)), 1)
        return_origin: bool = setting.get("return_origin", False)
        return_every: int = max(int(setting.get("return_every_rounds", 1)), 1)
        click_origin: bool = setting.get("click_origin", False)
        click_before: bool = setting.get("click_before_target", False)
        max_rounds: int = int(setting.get("max_rounds", 0))
        start_delay: float = setting.get("start_delay", 5.0)

        if not skill_keys:
            self.sin_out.emit("未配置技能按键，请先在「设置 → 自动技能设置」里添加技能按键。")
            self.sin_run_status.emit(False)
            self.mutex.unlock()
            return None

        self.sin_out.emit(f"自动技能：{len(skill_keys)} 个技能 {skill_keys}，"
                          f"切换目标={'开' if use_tab else '关'}，回原点={'开' if return_origin else '关'}")
        self.sin_out.emit(f"任务 {start_delay:.0f} 秒后开始，请把鼠标移到要打的目标位置…")
        self._sleep_check(start_delay)
        if not self.working:
            self.sin_out.emit("自动技能已取消")
            self.sin_run_status.emit(False)
            self.mutex.unlock()
            return None

        # 记录启动时的鼠标坐标(参考农夫种植的坐标记录方式)
        origin_pos: tuple = self.task_opt.get_mouse_pos()
        if origin_pos == (-1, -1):
            self.sin_out.emit("读取鼠标位置失败，请在开始任务时保持鼠标在游戏窗口内")
        else:
            self.sin_out.emit(f"已记录启动坐标: {origin_pos}")

        round_num: int = 0
        self.sin_out.emit("自动技能开始执行")

        while self.working:
            for hwnd in self.windows_handle_list:
                if not self.working:
                    break

                round_num += 1
                if 0 < max_rounds < round_num:
                    self.sin_out.emit(f"已执行 {round_num - 1} 轮，达到设定次数，任务结束")
                    self.working = False
                    break

                if not self.task_opt.activate(hwnd):
                    self.sin_out.emit(f"窗口:{hwnd} 激活失败，跳过本轮")
                    time.sleep(0.5)
                    continue

                # 1. 回到启动坐标
                if return_origin and origin_pos != (-1, -1) and round_num % return_every == 0:
                    self.task_opt.move_mouse_to(origin_pos)
                    if click_origin:
                        self.task_opt.click_left()
                        self._sleep_check(0.1)

                # 2. 切换目标
                if use_tab and round_num % tab_every == 0:
                    if self.task_opt.press_key(tab_key, key_hold):
                        self.sin_out.emit(f"第 {round_num} 轮：切换目标({tab_key})")
                    self._sleep_check(0.15)

                # 3. 每轮开始时点击一下目标(可选)
                if click_before:
                    self.task_opt.click_left()
                    self._sleep_check(0.1)

                # 4. 依次释放技能
                for key_name in skill_keys:
                    if not self.working:
                        break
                    self.task_opt.press_key(key_name, key_hold)
                    self._sleep_check(skill_interval)

                if not self.working:
                    break

                self.status_bar.emit(round_num)
                if round_num % 10 == 0:
                    self.sin_out.emit(f"已完成 {round_num} 轮技能循环")
                self._sleep_check(round_interval)

        self.task_opt.release_all_key()
        self.sin_out.emit(f"自动技能结束，共执行 {round_num} 轮")
        self.sin_run_status.emit(False)
        self.mutex.unlock()
        return None
