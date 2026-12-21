import configparser
import os
import time

from PySide6.QtCore import QThread, Signal, QWaitCondition, QMutex

from DeskFunc.TaskBussinese.danceButton import FindButton
from Utils.FindWindowsImage import WindowsCapture, WindowsHandle, PicCapture
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostBoards, get_random_time

# 每个窗口的轮询间隔（秒），是"同一个窗口两次识别之间的时间"。
# 原来多窗口时循环里没有任何等待，识别一完成就立刻抓下一帧，CPU 一直被打满；
# 团练/授业的按键提示会停留 1~2 秒，0.7 秒发现一次够用（原单窗口模式按完键本来就睡 0.5 秒）。
# 想更灵敏就调到 0.5，想更省 CPU 就调到 1.0，写在 app_config.ini 的 [performance] 段。
DEFAULT_POLL_INTERVAL: float = 0.7


def _load_poll_interval() -> float:
    """从 app_config.ini 读轮询间隔，读不到就用默认值"""
    try:
        cfg = configparser.ConfigParser(interpolation=None)
        if os.path.exists("app_config.ini"):
            cfg.read("app_config.ini", encoding="utf-8")
            value = cfg.getfloat("performance", "dance_poll_interval", fallback=DEFAULT_POLL_INTERVAL)
            return max(0.05, float(value))
    except Exception:
        pass
    return DEFAULT_POLL_INTERVAL


def input_key_by_ghost(key_list: list):
    """
    :param key_list:
    :return:
    """
    wait_time = 0.3
    time.sleep(0.1)
    for n in range(len(key_list)):
        key: str = key_list[n]
        if key == 'J':
            SetGhostBoards().click_press_and_release_by_key_name('J')
        elif key == 'K':
            SetGhostBoards().click_press_and_release_by_key_name("K")
        elif key == 'UP':
            SetGhostBoards().click_press_and_release_by_code(38)
        elif key == 'Down':
            SetGhostBoards().click_press_and_release_by_code(40)
        elif key == 'Left':
            SetGhostBoards().click_press_and_release_by_code(37)
        elif key == 'Right':
            SetGhostBoards().click_press_and_release_by_code(39)
        elif key == 'L':
            SetGhostBoards().click_press_and_release_by_key_name('L')
        time.sleep(get_random_time(wait_time))


# 定义映射关系
mapping = {
    "UP": "上",
    "Down": "下",
    "Left": "左",
    "Right": "右",
    "J": "J",
    "K": "K",
    "L": "L",
}


class DanceThByFindPic(QThread):

    sin_out = Signal(str)  # 日志打印
    status_bar = Signal(int)  # 底部状态栏打印
    sin_run_status = Signal(bool)  # 线程执行状态

    def __init__(self):
        super().__init__()

        self._hwnd_list: list = []

        self.windows_cap = WindowsCapture()  # 截图
        self.windows_opt = WindowsHandle()  # 激活窗口
        self.find_button = FindButton()
        self.dance_type = None
        self.poll_interval: float = _load_poll_interval()  # 单窗口轮询节拍

        self.working = True
        self.cond = QWaitCondition()
        self.mutex = QMutex()

        # 建议搜索区域的播报节流（只在变化时提示，避免刷屏）
        self._last_roi_report: float = 0.0
        self._last_roi_suggest: str = ""
        self._size_checked: bool = False
        # 连续多少轮没找到按钮（用于提示"搜索区域可能设窄了"）
        self._empty_cycles: int = 0
        self._roi_narrow_warned: bool = False
        # 进程 CPU 自报：每 60 秒一行，方便判断到底吃多少 CPU
        self._cpu_cpu0: float = time.process_time()
        self._cpu_wall0: float = time.time()
        self._cpu_frames: int = 0
        self._cpu_skipped: int = 0

    def _report_cpu(self):
        """每分钟报一次：整个进程（含所有线程）平均占几个 CPU 核"""
        now = time.time()
        wall = now - self._cpu_wall0
        if wall < 60:
            return
        cpu = time.process_time() - self._cpu_cpu0
        frames, skipped = self._cpu_frames, self._cpu_skipped
        self._cpu_cpu0, self._cpu_wall0 = time.process_time(), now
        self._cpu_frames = self._cpu_skipped = 0
        try:
            cores = cpu / wall
            skip_pct = (skipped / frames * 100) if frames else 0.0
            self.sin_out.emit(
                f"团练：近 {wall:.0f} 秒做了 {frames} 次模板匹配"
                f"（跳过静止帧 {skipped} 次，占 {skip_pct:.0f}%），"
                f"本线程平均占用 {cores:.2f} 个 CPU 核")
        except Exception:
            pass

    def _configured_roi_text(self) -> str:
        """把当前配置的 dance_roi 转成和"建议值"同样格式的字符串，用于比较是否已经一致"""
        roi = getattr(self.find_button, "roi", None)
        if not roi:
            return ""
        try:
            if roi[0] == "pct":
                return "{0}%,{1}%,{2}%,{3}%".format(*[round(float(v) * 100) for v in roi[1:]])
            return "{0},{1},{2},{3}".format(*[int(v) for v in roi[1:]])
        except Exception:
            return ""

    def _maybe_report_roi(self):
        """识别到按钮后，若已统计出稳定的出现区域，就在日志里提示一次可用的 dance_roi"""
        now = time.time()
        if now - self._last_roi_report < 60:
            return
        self._last_roi_report = now
        try:
            report = self.find_button.roi_suggestion_report()
        except Exception:
            return
        suggest = report.get("text") or ""
        if not suggest or suggest == self._last_roi_suggest:
            return
        self._last_roi_suggest = suggest
        # 配置里已经是这块区域了，就别再劝一次
        if suggest == self._configured_roi_text():
            return
        # 讲清楚这块区域有多可信：cover=历史命中点落在区域内的比例，area=搜索面积占比
        cover = report.get("coverage", 1.0)
        area = report.get("area_ratio", 0.0)
        detail = ""
        if area > 0:
            detail = f"，搜索面积缩到 {area * 100:.0f}%，理论快约 {1 / area:.1f} 倍"
            if cover < 1.0:
                detail += f"（覆盖 {cover * 100:.0f}% 的历史命中）"
        self.sin_out.emit(
            f"已统计到团练按钮的出现区域（{report.get('frames', 0)} 帧 / "
            f"{report.get('hits', 0)} 次命中），在 app_config.ini 里设置 "
            f"dance_roi = {suggest} 可明显降低 CPU 占用{detail}（需重启生效）")

    def _check_roi_too_narrow(self):
        """
       设了 dance_roi 却长时间一个按钮都认不出来 → 多半是区域设窄了。
        只在"配置了区域"时提示，且只提示一次，避免刷屏。
        """
        if self._roi_narrow_warned or getattr(self.find_button, "roi", None) is None:
            return
        if self._empty_cycles < 90:      # 90 轮 ≈ 63 秒，正常等下一轮不会触发
            return
        self._roi_narrow_warned = True
        self.sin_out.emit(
            "已连续 1 分钟没有识别到任何按钮。如果此时游戏里明明有按键提示，"
            "说明 app_config.ini 里的 dance_roi 设窄了，把那一行删掉即可恢复整屏识别。")

    def __del__(self):
        self.working = False

    def stop_stak(self):
        """
        线程暂停,所有参数重置为null
        :return:
        """
        self.working = False

    def init_task_param(self, hwnd_list: list, dance_type: str):
        """
        初始化执行参数
        :param dance_type: grey 或者 green
        :param hwnd_list: 需要检测的窗口句柄
        :return:
        """
        self._hwnd_list = hwnd_list
        self.dance_type = dance_type
        self.working = True

    def run(self):
        self.mutex.lock()  # 先加锁

        find_button_count: int = 0  # 当前是第几轮执行
        self.sin_run_status.emit(True)  # 发送消息，任务开始执行了
        while self.working:

            self.status_bar.emit(find_button_count)  # 打印一下执行了几次按钮
            if not self.working:
                break
            # 整轮（所有窗口走一遍）共用一个节拍预算：
            # 这样"每个窗口多久看一次"就等于 poll_interval，不随窗口数量翻倍。
            _cycle_start = time.time()
            _hit_this_cycle = False
            _m0, _s0 = self.find_button.stats_matched, self.find_button.stats_skipped
            for hwnd in self._hwnd_list:
                # 2种模式都执行一次。先找团练授业，如果没有找到就去找绿色的上下左右

                if not self.working:
                    break
                # start_time = time.time()

                _w_cap: PicCapture = self.windows_cap.capture(hwnd)
                if _w_cap is None:
                    continue

                # 客户区尺寸一变，按旧尺寸截的模板就匹配不上了，第一次抓图时提醒一次
                if not self._size_checked:
                    self._size_checked = True
                    try:
                        _warn = self.find_button.check_frame_size(_w_cap.pic_width, _w_cap.pic_height)
                    except Exception:
                        _warn = ""
                    if _warn:
                        self.sin_out.emit(_warn)

                if self.dance_type == "grey":
                    _button_list: list = self.find_button.find_button(_w_cap.pic_content, hwnd)
                else:
                    _button_list: list = self.find_button.find_button_green(_w_cap.pic_content)

                if len(_button_list) == 0:
                    # 如果没有找到按钮，那么就可以下一个了
                    continue

                self._empty_cycles = 0
                _hit_this_cycle = True

                # end_time = time.time()
                # time_diff = end_time - start_time

                # 将时间差转换为字符串并打印
                # print("执行时间:" + str(time_diff) + str(_button_list))

                if not self.windows_opt.activate_windows(hwnd):
                    self.sin_out.emit(f"窗口: {hwnd} 激活失败,任务停止执行")
                    self.working = False
                    break

                input_key_by_ghost(_button_list)  # 输入按钮
                find_button_count += 1
                self.sin_out.emit(f"按钮: {''.join(list(map(lambda x: mapping[x], _button_list)))}")
                self._maybe_report_roi()

            if not _hit_this_cycle:
                self._empty_cycles += 1
                self._check_roi_too_narrow()

            # 统计这一轮到底做了几次模板匹配、跳过了几次静止帧，供每分钟的性能播报使用
            self._cpu_frames += self.find_button.stats_matched - _m0
            self._cpu_skipped += self.find_button.stats_skipped - _s0
            self._report_cpu()

            # 补齐本轮剩余的节拍时间，避免识别一完成就立刻抓下一帧把 CPU 打满
            _rest = self.poll_interval - (time.time() - _cycle_start)
            if _rest > 0:
                time.sleep(_rest)
        # 任务停了就立刻把前台还给用户，不用等空闲超时
        try:
            self.windows_opt.release_foreground()
        except Exception:
            pass
        self.sin_run_status.emit(False)  # 发送消息，任务结束了
        self.mutex.unlock()  # 解锁
        return None
