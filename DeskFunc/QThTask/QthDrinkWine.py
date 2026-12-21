# coding: utf-8
"""
自动喝酒(练酒量)任务线程

每碗流程:
  1. 确认背包打开并停在"物品"页(必要时按开包键 / 点"物品"标签)
  2. 在这一帧里找启用的酒名模板(二锅头/富春水/葡萄酒)
  3. 鼠标移过去右键喝掉
  4. 按节奏(酒量档位对应秒数 或 固定间隔)等下一碗，期间随时可停

防醉原理：酒量小等 buff 剩约 15 秒、酒量中约 25 秒再喝下一碗就不会醉，
所以默认按档位给间隔；档位秒数可以在设置界面里按自己实测改。
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.findDrinkWine import DrinkWineOperator
from Utils.loadResources import get_drink_wine_setting


class DrinkWineQth(QThread):
    """
    自动喝酒(练酒量)
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    # 连续多少轮找不到酒/打不开背包就停，避免无限空转
    MAX_MISS_ROUNDS: int = 15

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self.windows_handle_list: list = []
        self.task_opt = DrinkWineOperator(log_callback=self.sin_out.emit)

    def stop_execute_init(self):
        """通知线程停止"""
        self.working = False

    def get_param(self, windows_handle_list: list):
        """初始化窗口列表"""
        self.working = True
        self.windows_handle_list = windows_handle_list

    def _sleep_check(self, seconds: float):
        """带停止检查的等待：分小段睡，点了停止能马上退出"""
        _end = time.time() + max(float(seconds), 0.0)
        while self.working:
            _left = _end - time.time()
            if _left <= 0:
                break
            time.sleep(min(_left, 0.25))

    @staticmethod
    def _resolve_interval(setting: dict) -> tuple:
        """
        算出每碗之间的等待秒数
        :return: (秒数, 说明文字)
        """
        capacity: str = setting.get("capacity", "小")
        waits: dict = setting.get("capacity_wait") or {}
        if setting.get("pace_mode", "capacity") == "fixed":
            return float(setting.get("fixed_interval", 15.0)), "固定间隔"
        return float(waits.get(capacity, 15.0)), f"酒量档位:{capacity}"

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)

        setting: dict = get_drink_wine_setting()
        enabled: list = list(setting.get("wines") or [])
        bag_key: str = setting.get("bag_key", "b")
        max_bowls: int = int(setting.get("max_bowls", 0))
        open_bag_wait: float = float(setting.get("open_bag_wait", 0.60))
        before_delay: float = float(setting.get("click_before_delay", 0.08))
        after_delay: float = float(setting.get("click_after_delay", 0.25))
        interval, pace_text = self._resolve_interval(setting)

        # 每次启动重新读一遍配置，改完设置不用重启程序
        self.task_opt.reload()

        def _finish(message: str):
            self.sin_out.emit(message)
            self.sin_run_status.emit(False)
            self.mutex.unlock()

        if not enabled:
            _finish("自动喝酒：没有勾选任何酒种，请先在“喝酒设置”里勾选要喝的酒。")
            return None

        usable = self.task_opt.usable_wines(enabled)
        missing = self.task_opt.missing_wines(enabled)
        if missing:
            self.sin_out.emit(
                f"还缺这些酒的模板，已跳过：{'、'.join(missing)}"
                "（把背包里酒名的截图放到 Resources/ImageTemplate/PicDrinkWine/ 对应文件名即可）")
        if not usable:
            _finish("自动喝酒：勾选的酒都没有模板文件，任务结束。"
                    "请在 Resources/ImageTemplate/PicDrinkWine/ 放 二锅头.png / 富春水.png / 葡萄酒.png")
            return None

        self.sin_out.emit(
            f"自动喝酒开始：酒种={'、'.join(n for n, _ in usable)}，节奏={pace_text} {interval:.0f} 秒，"
            f"开包键={bag_key}，最多={'不限' if max_bowls <= 0 else f'{max_bowls} 碗'}")

        bowls: int = 0
        miss_rounds: int = 0
        last_error: str = ""

        while self.working:
            for hwnd in self.windows_handle_list:
                if not self.working:
                    break
                if max_bowls > 0 and bowls >= max_bowls:
                    self.sin_out.emit(f"已喝 {bowls} 碗，达到设定数量，任务结束")
                    self.working = False
                    break

                # 1. 确保背包打开且在"物品"页
                bag_open: bool = self.task_opt.open_bag(hwnd, bag_key, open_bag_wait)
                # 2. 找酒(同一帧里找启用的几种酒)
                #    背包标签没认出来也先直接找一次：酒模板能认到的就照喝，别被标签模板误判卡住
                hit = self.task_opt.find_wine(hwnd, enabled)
                if hit is None:
                    if not bag_open:
                        miss_rounds += 1
                        if miss_rounds in (1, 5, 10, self.MAX_MISS_ROUNDS - 1):
                            self.sin_out.emit("没检测到背包打开(物品标签页)，请确认游戏里按 "
                                              f"{bag_key} 能打开背包且没被别的界面挡住")
                        if miss_rounds >= self.MAX_MISS_ROUNDS:
                            last_error = "连续多轮打不开背包，任务结束"
                            self.working = False
                            break
                        self._sleep_check(0.8)
                        continue
                    miss_rounds += 1
                    if miss_rounds in (1, 5, 10, self.MAX_MISS_ROUNDS - 1):
                        self.sin_out.emit(
                            f"背包里没找到酒(已喝 {bowls} 碗)，看看酒是不是在“物品”页、"
                            "或者这一种已经喝完了")
                    if miss_rounds >= self.MAX_MISS_ROUNDS:
                        last_error = f"连续 {self.MAX_MISS_ROUNDS} 轮没找到酒(可能喝完了)，任务结束"
                        self.working = False
                        break
                    self._sleep_check(0.6)
                    continue

                miss_rounds = 0
                wine_name, point = hit

                # 3. 右键喝掉
                if not self.task_opt.use_wine(hwnd, point, before_delay, after_delay):
                    self.sin_out.emit("右键喝酒失败，稍后重试")
                    self._sleep_check(0.5)
                    continue

                bowls += 1
                self.status_bar.emit(bowls)
                if bowls == 1 or bowls % 10 == 0:
                    self.sin_out.emit(
                        f"已喝 {bowls} 碗({wine_name})，下一碗约 {interval:.0f} 秒后再喝")

                # 4. 等下一碗：防醉的关键就是这口等待
                self._sleep_check(interval)

        # 收尾：结束前把背包关掉，不影响后续操作
        for hwnd in self.windows_handle_list:
            try:
                self.task_opt.close_bag(hwnd, bag_key)
            except Exception:
                pass

        if last_error:
            self.sin_out.emit(last_error)
        self.sin_out.emit(f"自动喝酒结束，共喝 {bowls} 碗")
        self.sin_run_status.emit(False)
        self.mutex.unlock()
        return None
