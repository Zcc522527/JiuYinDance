import os
import time

import cv2
import win32gui
from PySide6.QtCore import QThread, Signal, QWaitCondition, QMutex

from Utils.FindWindowsImage import WindowsCapture, WindowsHandle, PicCapture


class ScreenGameQth(QThread):
    """
    截图
    """
    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    def __init__(self):
        super().__init__()

        self.pic_save_path = None
        self.working = True
        self.cond = QWaitCondition()
        self.mutex = QMutex()
        self.windows_cap = WindowsCapture()
        self.windows_activate = WindowsHandle()
        self.windows_handle_list = []

    def __del__(self):
        # 线程状态改为和线程终止
        # self.wait()
        self.working = False

    def stop_execute_init(self):
        """
        线程暂停,所有参数重置为null
        :return:
        """
        self.working = False

    def get_param(self, windows_handle_list: list, pic_save_path: str):
        """
        线程用到的参数初始化一下
        :return:
        """
        self.working = True
        self.cond.wakeAll()
        self.windows_handle_list = windows_handle_list
        self.pic_save_path = pic_save_path

    def run(self):
        self.mutex.lock()  # 先加锁

        # 先创建一个文件
        time_str_m = time.strftime("%H_%M", time.localtime(int(time.time())))
        pic_file_path = self.pic_save_path + "/JiuYinScreenPic/" + time_str_m + "/"
        if not os.path.exists(pic_file_path):  # 如果主目录+小时+分钟这个文件路径不存在的话
            os.makedirs(pic_file_path)

        self.sin_run_status.emit(True)  # 发送消息，人物开始

        _cap_pic_count: int = 0  # 截图数量

        while 1:
            if not self.working:
                break

            for hi in self.windows_handle_list:
                if not WindowsCapture.windows_handle_visible(hi):
                    # 最小化的窗口先恢复出来，用户点截图就是要看画面
                    if win32gui.IsIconic(hi):
                        self.windows_activate.activate_windows(hi)
                        time.sleep(0.4)
                    if not WindowsCapture.windows_handle_visible(hi):
                        self.sin_out.emit(f"窗口 {hi} 无法显示，请先把游戏窗口打开再截图")
                        self.working = False
                        break

                pic_content_obj: PicCapture = self.windows_cap.capture(hi)
                if pic_content_obj is None:
                    # 兜底：把窗口切到前台再抓一次（部分渲染方式只在最前时能抓到画面）
                    self.windows_activate.activate_windows(hi)
                    time.sleep(0.25)
                    pic_content_obj = self.windows_cap.capture(hi)
                if pic_content_obj is None:
                    self.sin_out.emit("窗口截图失败，请确认游戏窗口没有被最小化或完全遮挡")
                    self.working = False
                    break

                if min(pic_content_obj.pic_height, pic_content_obj.pic_width) > 0:
                    time_str_s = time.strftime("%H_%M_%S", time.localtime(int(time.time())))
                    # 压缩等级 1 而不是默认的 3：PNG 是无损的，画面完全一样，
                    # 但编码速度快 40% 左右（实测 245ms -> 146ms），文件大一些。
                    # 每秒存一张 1904x1001 的图，编码是这里真正的 CPU 大头。
                    cv2.imwrite(f"{pic_file_path}{time_str_s}.png", pic_content_obj.pic_content,
                                [int(cv2.IMWRITE_PNG_COMPRESSION), 1])
                    _cap_pic_count += 1
                    self.status_bar.emit(_cap_pic_count)
                    if _cap_pic_count == 1:
                        self.sin_out.emit(f"已保存截图: {pic_file_path}")
                time.sleep(1)
        self.sin_out.emit("窗口截图结束")
        self.sin_run_status.emit(False)  # 发送消息，任务结束了
        self.mutex.unlock()
        return None
