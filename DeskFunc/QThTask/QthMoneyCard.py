# coding: utf-8
import datetime
import time

from PySide6.QtCore import QThread, Signal, QWaitCondition, QMutex

from DeskFunc.TaskBussinese.MoneyCard import FindGiftCard
from Utils.FindWindowsImage import WindowsHandle, WindowsCapture, PicCapture
from Utils.ImageUtils.MonitorDisplay import coordinate_change_from_windows
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse


class OpenGiftCard(QThread):
    """
    9点开卡
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)  # 线程执行状态

    def __init__(self):
        super().__init__()

        self.working = True
        self.cond = QWaitCondition()

        self.windows_opt = WindowsHandle()
        self.windows_cap = WindowsCapture()
        self.mutex = QMutex()
        self.windows_handle_list = []

        self.find_gift_card = FindGiftCard()
        self.mouse = SetGhostMouse()


    def __del__(self):
        # 线程状态改为和线程终止
        # self.wait()
        self.working = False

    # 礼卡任务时段: 20:59:55 开始,每4分钟一轮(礼卡刷新周期),每轮在前5秒内触发,22点结束
    ACTIVE_FIRST = datetime.time(20, 59, 55)
    ACTIVE_END = datetime.time(22, 0, 0)
    WINDOW_SECONDS: int = 5  # 每轮触发窗口:轮次起点的前5秒
    INTERVAL_SECONDS: int = 240  # 轮次间隔:4分钟

    @classmethod
    def check_local_time(cls) -> bool:
        """
        当前时间是否处于某一轮礼卡刷新的前5秒窗口内
        轮次: 20:59:55, 21:03:55, 21:07:55, ... 21:59:55
        """
        _now = datetime.datetime.now()
        _t = _now.time()
        if _t >= cls.ACTIVE_END or _t < cls.ACTIVE_FIRST:
            return False
        _base = _now.replace(hour=20, minute=59, second=55, microsecond=0)
        _elapsed = (_now - _base).total_seconds()
        if _elapsed < 0:
            return False
        return (_elapsed % cls.INTERVAL_SECONDS) < cls.WINDOW_SECONDS

    def stop_execute_init(self):
        """
        线程暂停,所有参数重置为null
        :return:
        """
        self.working = False

    def get_param(self, windows_handle_list: list):
        """
        线程用到的参数初始化一下
        :return:
        """
        self.working = True
        self.windows_handle_list = windows_handle_list

    def run(self):
        self.mutex.lock()  # 先加锁

        _is_open_card_hwnd: list = []  # 成功开卡了的窗口
        _is_no_card_hwnd: list = []  # 没有礼卡的窗口
        _open_card_count: int = 0  # 开了几次卡

        self.sin_run_status.emit(True)
        self.sin_out.emit("礼卡任务已启动：20:59:55 起每4分钟一轮自动开卡(至22点共16轮,22点自动结束)，可随时点\"停止执行\"或按鼠标中键停止")

        while 1:
            if not self.working:
                break

            if not self.check_local_time():
                _now = datetime.datetime.now().time()
                if _now < OpenGiftCard.ACTIVE_FIRST:
                    # 还没到20:59:55，等待
                    time.sleep(1)
                    continue
                if _now >= OpenGiftCard.ACTIVE_END:
                    # 已过22点，任务自动结束
                    self.sin_out.emit("已到22点，礼卡任务自动结束")
                    break
                # 处于两轮之间的间隙，等待下一轮
                time.sleep(1)
                continue

            if len(_is_no_card_hwnd + _is_open_card_hwnd) == len(self.windows_handle_list):
                self.sin_out.emit("所有窗口已全部处理完毕，稍后重新检查...")
                # 等待30秒后重新检查(期间可能获得新的礼卡)，等待中可随时手动停止
                _wait_seconds: int = 30
                while _wait_seconds > 0 and self.working:
                    time.sleep(1)
                    _wait_seconds -= 1
                _is_no_card_hwnd.clear()
                _is_open_card_hwnd.clear()
                continue

            # 先把背包打开,并检查是否有礼卡，如果包裹里没有礼卡的花那就没啥意义了啊
            for hwnd_i in self.windows_handle_list:

                if hwnd_i in _is_no_card_hwnd or hwnd_i in _is_open_card_hwnd:
                    time.sleep(0.5)
                    continue

                self.sin_out.emit(f"窗口id:{hwnd_i} 正在开卡")
                if not self.find_gift_card.find_backpack(hwnd_i):
                    self.sin_out.emit(f"窗口id:{hwnd_i} 未成功打开背包")
                    if hwnd_i not in _is_no_card_hwnd:
                        _is_no_card_hwnd.append(hwnd_i)
                    continue

                self.status_bar.emit(_open_card_count)

                if not self.working:
                    break

                # 查询一下有没有礼卡
                if not self.find_gift_card.find_gift_card(hwnd_i):
                    self.sin_out.emit(f"窗口id:{hwnd_i} 未找到礼卡")
                    if hwnd_i not in _is_no_card_hwnd:
                        _is_no_card_hwnd.append(hwnd_i)
                    # 如果没有礼卡，
                    continue

                self.windows_opt.activate_windows(hwnd_i)
                time.sleep(0.6)

                _index_x, _index_y = 0, 0
                for run_i in range(50):

                    if not self.working:
                        self.sin_out.emit(f"窗口id:{hwnd_i} 因working状态跳出，当前循环: {run_i}")
                        break

                    # # 检测一些鼠标的位置，如果人为移动的鼠标，那说明有突发情况，需要停止
                    # x, y = SetGhostMouse().get_mouse_x_y()
                    # if _index_x == 0 and _index_y == 0:
                    #     _index_x, _index_y = x, y
                    # elif x != _index_x or y != _index_y:
                    #     self.sin_out.emit(f"发现鼠标移动,或许有突发情况，停止开卡")
                    #     self.working = False
                    #     break

                    if not self.windows_opt.activate_windows(hwnd_i):
                        self.sin_out.emit(f"窗口id:{hwnd_i} 未成功激活")
                        continue

                    SetGhostMouse().click_mouse_right_button()
                    time.sleep(0.4)
                    is_loading = self.find_gift_card.find_open_loading(hwnd_i)

                    if is_loading:
                        self.sin_out.emit(f"窗口id:{hwnd_i} 已开卡...")
                        _open_card_count += 1
                        self.status_bar.emit(_open_card_count)

                        if hwnd_i not in _is_open_card_hwnd:
                            _is_open_card_hwnd.append(hwnd_i)
                        break
                    time.sleep(0.1)
            if len(_is_open_card_hwnd) != 0:
                time.sleep(2)
                for is_ok_h in _is_open_card_hwnd:
                    self.windows_opt.activate_windows(is_ok_h)
                    time.sleep(0.6)
                    # 鼠标移动一下，避免挡住了包裹的图标
                    m_x, m_y = SetGhostMouse().get_mouse_x_y()
                    w_point = coordinate_change_from_windows(is_ok_h, (m_x - 10, m_y - 10))
                    SetGhostMouse().move_mouse_to(w_point[0], w_point[1])
                    # 如果有“获取全部”的按钮的话，那么就全部关掉吧
                    if self.find_gift_card.click_get_all(is_ok_h):
                        self.sin_out.emit(f"窗口id:{is_ok_h} 没有钱,领取一些丹药")
                    else:
                        self.sin_out.emit(f"窗口id:{is_ok_h} 开到钱了")
            _is_no_card_hwnd.clear()  # 清理掉，下一轮(4分钟后)重新检查,期间可能获得新的礼卡
            _is_open_card_hwnd.clear()  # 清理掉

            # 本轮处理完毕,回到循环顶部等待下一个4分钟窗口(等待中可随时手动停止)


        self.mutex.unlock()
        self.sin_run_status.emit(False)
        return None
