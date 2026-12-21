"""
查询游戏窗口中的图标
"""
import configparser
import ctypes
import os
import sys
import threading
import time
from collections import namedtuple
from ctypes import windll, c_ubyte, wintypes, byref, POINTER
from typing import List, Optional, Any

import cv2
import numpy as np
import psutil
import win32con
import win32gui
import win32process
import win32ui

from Utils.ImageUtils.FindImageTemplate import find_all_template, match_templates_on_frame, match_multi_on_frame
from Utils.ImageUtils.MonitorDisplay import coordinate_change_from_windows

PicCapture = namedtuple("PicCapture", ["pic_content", "pic_width", "pic_height"])


class WindowsCapture:
    """
    窗口截图
    """

    def __init__(self):
        self.GetDC = windll.user32.GetDC
        self.CreateCompatibleDC = windll.gdi32.CreateCompatibleDC
        self.GetClientRect = windll.user32.GetClientRect
        self.CreateCompatibleBitmap = windll.gdi32.CreateCompatibleBitmap
        self.SelectObject = windll.gdi32.SelectObject
        self.BitBlt = windll.gdi32.BitBlt
        self.SRCCOPY = 0x00CC0020
        self.GetBitmapBits = windll.gdi32.GetBitmapBits
        self.DeleteObject = windll.gdi32.DeleteObject
        self.DeleteDC = windll.gdi32.DeleteDC
        self.ReleaseDC = windll.user32.ReleaseDC
        # 每个窗口实际可用的抓取方式缓存: 先试上次成功的那种，避免每次都把三种都跑一遍
        self._method_cache: dict = {}
        # 最近一次成功用的方式名，界面上可以显示出来，方便判断当前环境
        self.last_method: str = ""

    PW_CLIENTONLY = 0x00000001
    PW_RENDERFULLCONTENT = 0x00000002

    # 显式声明参数类型，避免 64 位下句柄被当成 32 位整数截断
    try:
        windll.user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        windll.user32.PrintWindow.restype = wintypes.BOOL
        windll.user32.ClientToScreen.argtypes = [wintypes.HWND, POINTER(wintypes.POINT)]
        windll.user32.ClientToScreen.restype = wintypes.BOOL
        windll.user32.GetForegroundWindow.restype = wintypes.HWND

        # BitBlt 截图链路上所有涉及句柄的调用都要声明类型：
        # 不声明的话返回值和参数按 32 位 int 处理，64 位下句柄可能被截断，
        # 表现为"偶尔截图失败"或"清理时删错了对象"。
        windll.user32.GetDC.argtypes = [wintypes.HWND]
        windll.user32.GetDC.restype = wintypes.HDC
        windll.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        windll.user32.ReleaseDC.restype = ctypes.c_int
        windll.user32.GetClientRect.argtypes = [wintypes.HWND, POINTER(wintypes.RECT)]
        windll.user32.GetClientRect.restype = wintypes.BOOL
        windll.gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        windll.gdi32.CreateCompatibleDC.restype = wintypes.HDC
        windll.gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        windll.gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        windll.gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        windll.gdi32.SelectObject.restype = wintypes.HGDIOBJ
        windll.gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        windll.gdi32.DeleteObject.restype = wintypes.BOOL
        windll.gdi32.DeleteDC.argtypes = [wintypes.HDC]
        windll.gdi32.DeleteDC.restype = wintypes.BOOL
        windll.gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.HDC,
                                        ctypes.c_int, ctypes.c_int, wintypes.DWORD]
        windll.gdi32.BitBlt.restype = wintypes.BOOL
        windll.gdi32.GetBitmapBits.argtypes = [wintypes.HBITMAP, ctypes.c_long,
                                               ctypes.c_void_p]
        windll.gdi32.GetBitmapBits.restype = ctypes.c_long
    except Exception:
        pass

    @staticmethod
    def frame_is_blank(frame: np.ndarray) -> bool:
        """
        判断截到的画面是不是黑屏/空帧。

        Direct3D 渲染的窗口用 BitBlt 常常只能拿到一片黑，需要换方式重抓。
        只看 RGB 三个通道：BGRA 的 alpha 恒为 255，带上它永远不会判成黑屏。
        抽样检查即可，不要对整个大数组做统计。
        """
        try:
            return int(frame[::16, ::16, :3].max()) < 8
        except Exception:
            return False

    @staticmethod
    def windows_handle_visible(handle_id: int) -> bool:
        """
        查询Windows窗口是否存在
        :param handle_id: 窗口id
        :return:
        """
        _check_result: bool = True
        if not win32gui.IsWindow(handle_id):
            _check_result = False
        else:
            if win32gui.IsIconic(handle_id):
                # IsIconic‌：返回一个布尔值，表示窗口是否最小化。如果窗口最小化，返回TRUE；否则返回FALSE。
                _check_result = False
            elif not win32gui.IsWindowVisible(handle_id):
                # IsWindowVisible‌：返回一个布尔值，表示窗口是否可见。如果窗口可见，返回TRUE；否则返回FALSE。
                _check_result = False
        return _check_result

    @staticmethod
    def _check_capture_width_height_is_zero(cap_pic_temp: PicCapture) -> bool:
        """
        检测这个截图是否有效，宽高是否存在 0 像素的情况
        :param cap_pic_temp: 截图
        :return: True，有效， False,无效
        """
        if 0 in [cap_pic_temp.pic_width, cap_pic_temp.pic_height]:
            # 如果宽或者高为0，表示这张图片有问题
            return False
        return True

    def _capture_bitblt(self, handle: int) -> Optional[PicCapture]:
        """
        使用BitBlt方法截图窗口

        GetWindowRect vs GetClientRect
        GetWindowRect 返回包括边框和标题栏的整个窗口区域坐标
        GetClientRect 返回不包括边框的客户区（实际内容区域）坐标，且左上角始终为(0,0)
        坐标原点位置
        对于窗口整体坐标：原点(0,0)位于窗口的左上角边框处
        对于客户区坐标：原点(0,0)位于去除边框后的可绘制区域左上角

        :param handle: 窗口句柄
        :return: 截图数据
        """
        handle = int(handle)
        if not self.windows_handle_visible(handle):
            return None

        r = wintypes.RECT()
        self.GetClientRect(handle, byref(r))
        width, height = r.right, r.bottom
        if width <= 0 or height <= 0:
            return None

        # 三个句柄都要在 finally 里释放：1920x1080 的缓冲区是 8MB，
        # 内存吃紧时 bytearray() 会抛 MemoryError，原来没有 try/finally，
        # 一抛就把 DC 和位图漏在进程里。
        dc = None
        cdc = None
        bitmap = None
        old_obj = None
        try:
            # 开始截图
            dc = self.GetDC(handle)
            cdc = self.CreateCompatibleDC(dc)
            bitmap = self.CreateCompatibleBitmap(dc, width, height)
            if not cdc or not bitmap:
                return None
            old_obj = self.SelectObject(cdc, bitmap)
            self.BitBlt(cdc, 0, 0, width, height, dc, 0, 0, self.SRCCOPY)

            # 截图是BGRA排列，因此总元素个数需要乘以4
            total_bytes = width * height * 4
            buffer = bytearray(total_bytes)
            byte_array = c_ubyte * total_bytes
            self.GetBitmapBits(bitmap, total_bytes, byte_array.from_buffer(buffer))

            # 返回截图数据为numpy.ndarray
            cap_pic = PicCapture(np.frombuffer(buffer, dtype=np.uint8).reshape(height, width, 4),
                                 width, height)
            if not self._check_capture_width_height_is_zero(cap_pic):
                return None
            return cap_pic
        except Exception:
            return None
        finally:
            # 先把它选出去再删，位图被选在 DC 里时删除会失败
            try:
                if cdc and old_obj:
                    self.SelectObject(cdc, old_obj)
                if bitmap:
                    self.DeleteObject(bitmap)
                if cdc:
                    self.DeleteDC(cdc)
                if dc:
                    self.ReleaseDC(handle, dc)
            except Exception:
                pass

    def _capture_printwindow(self, handle: int) -> Optional[PicCapture]:
        """
        用 PrintWindow 抓取窗口客户区。

        BitBlt 对 Direct3D / DWM 合成的窗口经常只能拿到黑屏；PrintWindow 配合
        PW_RENDERFULLCONTENT 会让窗口自己把当前画面画到我们的 DC 上，
        这类窗口也能拿到真实内容，而且不要求窗口在前台。
        """
        handle = int(handle)
        if not self.windows_handle_visible(handle):
            return None

        # 用"整窗尺寸"抓，再按客户区偏移裁掉边框和标题栏，
        # 保证和 BitBlt 抓出来的坐标系一致(左上角就是客户区左上角)。
        client_w, client_h = win32gui.GetClientRect(handle)[2:]
        if client_w <= 0 or client_h <= 0:
            return None
        win_l, win_t, win_r, win_b = win32gui.GetWindowRect(handle)
        win_w, win_h = win_r - win_l, win_b - win_t
        if win_w <= 0 or win_h <= 0:
            return None

        pt = wintypes.POINT(0, 0)
        if not windll.user32.ClientToScreen(wintypes.HWND(handle), byref(pt)):
            return None
        off_x = max(0, min(pt.x - win_l, win_w - client_w))
        off_y = max(0, min(pt.y - win_t, win_h - client_h))

        hwnd_dc = None
        mfc_dc = None
        save_dc = None
        bitmap = None
        try:
            hwnd_dc = win32gui.GetWindowDC(handle)
            mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
            save_dc = mfc_dc.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(mfc_dc, win_w, win_h)
            save_dc.SelectObject(bitmap)

            if not windll.user32.PrintWindow(wintypes.HWND(handle), save_dc.GetSafeHdc(),
                                             self.PW_RENDERFULLCONTENT):
                return None

            bmp_info = bitmap.GetInfo()
            bmp_array = np.frombuffer(bitmap.GetBitmapBits(True), dtype=np.uint8)
            full = bmp_array.reshape((bmp_info["bmHeight"], bmp_info["bmWidth"], 4))
            img = full[off_y:off_y + client_h, off_x:off_x + client_w]
            if img.shape[0] != client_h or img.shape[1] != client_w:
                return None
            cap_pic = PicCapture(np.ascontiguousarray(img), client_w, client_h)
            if not self._check_capture_width_height_is_zero(cap_pic):
                return None
            return cap_pic
        except Exception:
            return None
        finally:
            try:
                if bitmap is not None:
                    win32gui.DeleteObject(bitmap.GetHandle())
                if save_dc is not None:
                    save_dc.DeleteDC()
                if mfc_dc is not None:
                    mfc_dc.DeleteDC()
                if hwnd_dc is not None:
                    win32gui.ReleaseDC(handle, hwnd_dc)
            except Exception:
                pass

    def _capture_screen_region(self, handle: int) -> Optional[PicCapture]:
        """
        兜底：直接截屏幕上该窗口客户区所在的那块区域。

        前两种方式都拿不到内容时（例如独占全屏/特殊渲染），
        只要窗口是显示在屏幕上的，从桌面 DC 抠出来的就是玩家看到的画面。
        要求窗口在最前面且没有被遮挡。
        """
        handle = int(handle)
        if not self.windows_handle_visible(handle):
            return None
        # 只有窗口本身就在前台时，屏幕上那块区域才是它自己的画面
        if int(win32gui.GetForegroundWindow() or 0) != handle:
            return None

        r = wintypes.RECT()
        self.GetClientRect(handle, byref(r))
        width, height = r.right, r.bottom
        if width <= 0 or height <= 0:
            return None

        pt = wintypes.POINT(0, 0)
        if not windll.user32.ClientToScreen(wintypes.HWND(handle), byref(pt)):
            return None
        x, y = pt.x, pt.y

        screen_dc = None
        cdc = None
        bitmap = None
        try:
            screen_dc = windll.user32.GetDC(0)
            cdc = self.CreateCompatibleDC(screen_dc)
            bitmap = self.CreateCompatibleBitmap(screen_dc, width, height)
            self.SelectObject(cdc, bitmap)
            self.BitBlt(cdc, 0, 0, width, height, screen_dc, x, y, self.SRCCOPY)

            total_bytes = width * height * 4
            buffer = bytearray(total_bytes)
            byte_array = c_ubyte * total_bytes
            self.GetBitmapBits(bitmap, total_bytes, byte_array.from_buffer(buffer))
            img = np.frombuffer(buffer, dtype=np.uint8).reshape(height, width, 4)
            cap_pic = PicCapture(img, width, height)
            if not self._check_capture_width_height_is_zero(cap_pic):
                return None
            return cap_pic
        except Exception:
            return None
        finally:
            try:
                if bitmap is not None:
                    self.DeleteObject(bitmap)
                if cdc is not None:
                    self.DeleteObject(cdc)
                if screen_dc is not None:
                    windll.user32.ReleaseDC(0, screen_dc)
            except Exception:
                pass

    def capture(self, handle: int) -> Optional[PicCapture]:
        """
        抓取窗口客户区画面。

        依次尝试三种方式，取第一个"不是黑屏"的结果：
            1. BitBlt 窗口 DC      —— 最快，GDI 窗口直接可用，后台也能抓
            2. PrintWindow         —— Direct3D/DWM 窗口用这个，同样不要求在前台
            3. 截桌面屏幕区域      —— 兜底，需要窗口显示在最前面

        上次哪种成功过就优先用哪种，避免每次都白跑一遍。
        """
        handle = int(handle)
        candidates = [self._capture_bitblt, self._capture_printwindow, self._capture_screen_region]
        preferred = self._method_cache.get(handle)
        if preferred is not None:
            candidates.sort(key=lambda fn: 0 if fn is preferred else 1)

        first_result = None
        for func in candidates:
            cap_pic = func(handle)
            if cap_pic is None:
                continue
            if first_result is None:
                first_result = cap_pic
            if not self.frame_is_blank(cap_pic.pic_content):
                self._method_cache[handle] = func
                self.last_method = func.__name__.replace("_capture_", "")
                return cap_pic
        return first_result

    @staticmethod
    def _calculate_region_coordinates(hwnd: int, x: int, y: int, width: int, height: int) -> tuple:
        """计算区域截图的准确坐标"""
        # 获取窗口和客户区尺寸
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        window_width = right - left
        window_height = bottom - top

        client_rect = win32gui.GetClientRect(hwnd)
        client_width = client_rect[2] - client_rect[0]
        client_height = client_rect[3] - client_rect[1]

        # 计算边框尺寸
        border_width = (window_width - client_width) // 2
        title_height = window_height - client_height - border_width

        # 处理特殊坐标值
        x = -1 if x == -0 else x
        y = -1 if y == -0 else y

        # 转换坐标
        actual_x = client_width + x - width + border_width if x < 0 else x + border_width
        actual_y = client_height + y - height + title_height if y < 0 else y + title_height

        # 边界检查
        if (actual_x < border_width or actual_y < title_height or
                (actual_x + width) > (client_width + border_width) or
                (actual_y + height) > (client_height + title_height)):
            raise ValueError(f"坐标超出窗口范围，窗口尺寸: {client_width}*{client_height}")

        return actual_x, actual_y, width, height, client_width, client_height

    def capture_window_region(self, hwnd: int, x: int, y: int, width: int, height: int) -> Optional[PicCapture]:
        """
        根据坐标在窗口中截取一部分的画面。\n
        注意传的x和y别比实际窗口要大。\n
        注意传入的 x，y 的正负\n
        例如: \n
        1、截图左上角，宽高为100的画面: x=0, y=0, width=100, height=100\n
        2、截图右上角，宽高为100的画面: x=-0, y=0, width=100, height=100\n
        2、截图左下角，宽高为100的画面: x=0, y=-0, width=100, height=100\n
        2、截图右下角，宽高为100的画面: x=-0, y=-0, width=100, height=100\n

        GetWindowRect vs GetClientRect
        GetWindowRect 返回包括边框和标题栏的整个窗口区域坐标
        GetClientRect 返回不包括边框的客户区（实际内容区域）坐标，且左上角始终为(0,0)
        坐标原点位置
        对于窗口整体坐标：原点(0,0)位于窗口的左上角边框处
        对于客户区坐标：原点(0,0)位于去除边框后的可绘制区域左上角

        :param hwnd: 窗口句柄
        :param x: 截取区域的左上角 x 坐标，如果传负数，表示从右侧往左计算，计算规则与正数时相反
        :param y: 截取区域的左上角 y 坐标，如果传负数，表示有下往上计算，计算规则与正数时相反
        :param width: 要截取的宽度
        :param height: 要截取的高度
        :return:
        """

        hwnd = int(hwnd)

        if not self.windows_handle_visible(hwnd):
            return None

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        window_width = right - left
        window_height = bottom - top

        # 获取客户区尺寸（不含边框）
        client_rect = win32gui.GetClientRect(hwnd)
        client_width = client_rect[2] - client_rect[0]
        client_height = client_rect[3] - client_rect[1]

        # 计算边框和标题栏尺寸
        border_width = (window_width - client_width) // 2
        title_height = window_height - client_height - border_width

        # 针对 -0 特别处理一下，因为 -0 不太好判断。一般没有 +-0 这种概念
        x = -1 if x == -0 else x
        y = -1 if y == -0 else y

        # 处理负坐标转换（核心新增功能）
        if x < 0:
            x = client_width + x - width + border_width
        else:
            x += border_width

        if y < 0:
            y = client_height + y - height + title_height
        else:
            y += title_height

        # 边界检查
        if x < border_width or y < title_height or \
                (x + width) > (client_width + border_width) or \
                (y + height) > (client_height + title_height):
            raise ValueError("传的x,y坐标超出游戏窗口的实际大小了\n"
                             f"当前窗口的宽高为{client_width}*{client_height}")

        # 创建设备上下文
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()

        # 执行区域拷贝
        save_bitmap = win32ui.CreateBitmap()
        save_bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(save_bitmap)
        save_dc.BitBlt((0, 0), (width, height), mfc_dc, (x, y), win32con.SRCCOPY)

        # 转换为OpenCV格式
        bmp_info = save_bitmap.GetInfo()
        bmp_array = np.frombuffer(save_bitmap.GetBitmapBits(True), dtype=np.uint8)
        img = bmp_array.reshape((bmp_info['bmHeight'], bmp_info['bmWidth'], 4))
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        # 资源释放
        win32gui.DeleteObject(save_bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)

        cap_pic = PicCapture(img, width, height)
        if not self._check_capture_width_height_is_zero(cap_pic):
            return None
        return cap_pic


# ------------------------------------------------------------------ 前台借用
# 这个游戏（DirectInput/raw input）只认真实硬件事件，而硬件事件只会送给前台窗口：
# PostMessage / SendMessage / 伪造 WM_ACTIVATE 全部无效（实测变化幅度都在画面噪声内）。
# 所以"完全后台按键"做不到。退一步的做法是：需要按键时才把游戏窗口借到前台，
# 动作做完、空闲时间超过 grace 秒，立刻把前台还给用户原来的窗口。
BORROW_DEFAULT_ENABLED: bool = True
BORROW_DEFAULT_GRACE: float = 2.5   # 最后一次动作之后多久归还前台（秒）
BORROW_TICK: float = 0.1            # 后台线程的检查节拍


def _app_config_paths():
    """app_config.ini 可能的位置：先看当前工作目录，再看 exe/源码所在目录"""
    yield os.path.join(os.getcwd(), "app_config.ini")
    try:
        if getattr(sys, "frozen", False):
            base = os.path.dirname(os.path.abspath(sys.executable))
        else:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(base, "app_config.ini")
        if os.path.abspath(path) != os.path.abspath(os.path.join(os.getcwd(), "app_config.ini")):
            yield path
    except Exception:
        pass


def _load_borrow_config() -> tuple:
    """
    读取 [performance] return_foreground / foreground_grace，读不到就用默认值。

    必须用 ConfigParser(interpolation=None)：dance_roi 里带 % 号，
    默认插值器会当成变量名解析然后抛异常，整段配置就废了。
    """
    enabled, grace = BORROW_DEFAULT_ENABLED, BORROW_DEFAULT_GRACE
    try:
        cfg = configparser.ConfigParser(interpolation=None)
        for path in _app_config_paths():
            if os.path.exists(path):
                cfg.read(path, encoding="utf-8")
                break
        enabled = cfg.getboolean("performance", "return_foreground", fallback=enabled)
        grace = cfg.getfloat("performance", "foreground_grace", fallback=grace)
    except Exception:
        pass
    return bool(enabled), max(0.3, float(grace))


class ForegroundBorrower:
    """
    前台借用器：记录"借之前是谁在前台"，空闲下来由后台线程还回去。

    为什么要有 grace：任务线程里一次动作往往是
    activate -> 截图 -> 识别 -> 连续按键，中间不再调用 activate。
    如果切过去就立刻还，会出现"还了又抢"的闪烁；留一点余量让整段动作
    走完，用户完全感觉不到，只是动作结束后窗口自己退回去。
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._prev: int = 0        # 借用前的那个前台窗口
        self._game: int = 0        # 当前借用的游戏窗口
        self._deadline: float = 0.0
        self._thread: Optional[threading.Thread] = None
        self.enabled, self.grace = _load_borrow_config()

    # ---- 对外 ----
    def borrow(self, game_handle: int, prev_handle: int):
        """刚把 game_handle 抢到前台，prev_handle 是抢之前的前台窗口"""
        if not self.enabled:
            return
        game_handle = int(game_handle or 0)
        prev_handle = int(prev_handle or 0)
        if not game_handle or not prev_handle or prev_handle == game_handle:
            return
        with self._lock:
            if prev_handle == self._game:
                # 多开：正在借用 B，又切到游戏窗口 C，这时"被顶掉"的是我们自己的
                # 游戏窗口，不是用户的窗口，所以保留最初的 prev，只换 game。
                self._game = game_handle
            else:
                self._game = game_handle
                self._prev = prev_handle
            self._deadline = time.time() + self.grace
            need_start = self._thread is None or not self._thread.is_alive()
            if need_start:
                self._thread = threading.Thread(target=self._worker,
                                                name="fg-borrow", daemon=True)
                self._thread.start()

    def touch(self, game_handle: int):
        """游戏本来就在前台：只续命，不要把它记成"需要归还"的对象"""
        if not self.enabled:
            return
        game_handle = int(game_handle or 0)
        if not game_handle:
            return
        with self._lock:
            if self._game != game_handle:
                return
            self._deadline = time.time() + self.grace

    def release_now(self) -> bool:
        """立刻归还（任务结束时想马上拿回前台就调它）"""
        with self._lock:
            prev, game = self._prev, self._game
            self._prev = self._game = 0
            self._deadline = 0.0
        return self._restore(prev, game)

    @property
    def current(self) -> tuple:
        """(借用前的窗口, 当前借用的窗口)，没在借用时是 (0, 0)"""
        with self._lock:
            return self._prev, self._game

    # ---- 内部 ----
    @staticmethod
    def _restore(prev: int, game: int) -> bool:
        """只有当前前台仍是刚才借走的游戏窗口时才还，用户自己切走了就绝不抢"""
        try:
            prev, game = int(prev or 0), int(game or 0)
            if not prev or not game or prev == game:
                return False
            if not win32gui.IsWindow(prev):
                return False
            if int(win32gui.GetForegroundWindow() or 0) != game:
                return False
            return WindowsHandle._force_foreground(prev)
        except Exception:
            return False

    def _worker(self):
        while True:
            time.sleep(BORROW_TICK)
            try:
                with self._lock:
                    prev, game, deadline = self._prev, self._game, self._deadline
                if not prev or not game:
                    continue
                if time.time() < deadline:
                    continue
                # 二次确认：这期间可能被 touch/borrow 续过命，或者已经还过了
                with self._lock:
                    if (self._prev != prev or self._game != game
                            or time.time() < self._deadline):
                        continue
                    self._prev = self._game = 0
                    self._deadline = 0.0
                self._restore(prev, game)
            except Exception:
                pass


_BORROWER = ForegroundBorrower()


class WindowsHandle:

    @staticmethod
    def get_windows_handle() -> List[int]:
        """
        通过便利的方式获取所有的窗口id，然后过滤出我要的
        :return:
        """
        handle_list: List[int] = []
        hwnd_list: List[int] = []
        win32gui.EnumWindows(lambda hwnd, param: param.append(hwnd), hwnd_list)
        for handle_id in hwnd_list:
            main_text: str = win32gui.GetWindowText(handle_id)

            # 读取任务进程id
            thread_id, process_id = win32process.GetWindowThreadProcessId(handle_id)
            # Get the process name and executable path
            process: psutil.Process = psutil.Process(process_id)
            process_name: str = process.name()

            if main_text.find("九阴真经 ") == 0 and process_name == 'fxgame.exe':
                handle_list.append(handle_id)
        handle_list.sort()
        return handle_list

    @staticmethod
    def get_foreground_window() -> int:
        """当前前台窗口句柄（拿不到返回 0）"""
        try:
            return int(win32gui.GetForegroundWindow() or 0)
        except Exception:
            return 0

    @staticmethod
    def _force_foreground(windows_handle: int) -> bool:
        """
        把窗口强制切到前台（含 AttachThreadInput 绕过前台锁、Alt 键兜底）。
        只做切换这一件事，供 activate_windows 和 restore_foreground 共用。
        """
        current_foreground = win32gui.GetForegroundWindow()
        if windows_handle == current_foreground:
            return True
        try:
            if win32gui.IsIconic(windows_handle):
                win32gui.ShowWindow(windows_handle, win32con.SW_RESTORE)
            win32gui.ShowWindow(windows_handle, win32con.SW_SHOW)

            # Windows限制：只有前台进程才能调用 SetForegroundWindow，
            # 否则只会闪任务栏。多开切换时(前台已是另一个游戏窗口)必然失败，
            # 这里用 AttachThreadInput 把自己挂到前台窗口线程上绕过该限制。
            _cur_thread = windll.kernel32.GetCurrentThreadId()
            _fg_thread = 0
            if current_foreground:
                try:
                    _fg_thread, _ = win32process.GetWindowThreadProcessId(current_foreground)
                except Exception:
                    _fg_thread = 0
            _attached = False
            if _fg_thread and _fg_thread != _cur_thread:
                try:
                    win32process.AttachThreadInput(_cur_thread, _fg_thread, True)
                    _attached = True
                except Exception:
                    _attached = False

            try:
                win32gui.BringWindowToTop(windows_handle)
                win32gui.SetForegroundWindow(windows_handle)
            finally:
                if _attached:
                    try:
                        win32process.AttachThreadInput(_cur_thread, _fg_thread, False)
                    except Exception:
                        pass

            time.sleep(0.15)
            if win32gui.GetForegroundWindow() == windows_handle:
                return True

            # 兜底：模拟按下并释放 Alt 解除前台锁，再试一次
            try:
                win32gui.SetForegroundWindow(windows_handle)
                windll.user32.keybd_event(0x12, 0, 0, 0)                    # Alt 按下
                windll.user32.keybd_event(0x12, 0, 0x0002, 0)               # Alt 释放
                win32gui.SetForegroundWindow(windows_handle)
                time.sleep(0.15)
            except Exception:
                pass

            return win32gui.GetForegroundWindow() == windows_handle

        except (win32gui.error, AttributeError):
            return False

    @staticmethod
    def restore_foreground(prev_handle: int, game_handle: int) -> bool:
        """
        把前台还给"借用之前"的那个窗口。

        这个游戏的键鼠只接受硬件级输入，而硬件输入只会送给前台窗口，
        所以完全后台运行做不到；退而求其次：借用前台做完动作马上还回去，
        用户只会看到窗口闪一下。

        安全约束：只有当当前前台仍是刚才借用的游戏窗口时才还。
        期间用户自己切走了（比如点了别的窗口），就绝不抢回来。
        """
        return ForegroundBorrower._restore(prev_handle, game_handle)

    @staticmethod
    def activate_windows(windows_handle: int) -> bool:
        """
        激活窗口。

        顺便把"借用前台"登记下来：抢成功之后，只要后续没有新的动作，
        空闲 BORROW_DEFAULT_GRACE 秒就会自动把前台还给用户原来的窗口
        （app_config.ini 的 [performance] return_foreground = false 可关闭）。
        :param windows_handle: 窗口句柄
        :return: 激活是否成功
        """
        if not win32gui.IsWindow(windows_handle):
            return False
        _foreground = int(win32gui.GetForegroundWindow() or 0)
        if windows_handle == _foreground:
            # 本来就在前台，没有"欠"用户的前台，只续命
            _BORROWER.touch(windows_handle)
            return True
        _activated = WindowsHandle._force_foreground(windows_handle)
        if _activated:
            _BORROWER.borrow(windows_handle, _foreground)
        return _activated

    @staticmethod
    def release_foreground() -> bool:
        """立刻把借来的前台还回去（不等空闲超时）"""
        return _BORROWER.release_now()


class FindWindowsImageTemplate:
    """
    查询游戏窗口中的图标的位置
    """

    def __init__(self):
        self._windows_cap = WindowsCapture()

    def get_windows_image_rect(self, hwnd: int, template_image: np.ndarray,
                               threshold: float = 0.7,
                               max_cnt: int = 0,
                               auto_scale: tuple[float, float, float] = None,
                               edge: bool = False,
                               to_gray: bool = True,
                               result_type: int = 0,
                               coordinate_change_to_windows: bool = True) -> Optional[tuple]:
        """
        查询图标模板在游戏窗口中的匹配度最高的坐标，并将坐标映射到Windows窗口中。
        此坐标可被鼠标直接使用
        :param edge: 是否支持透明图层
        :param threshold: 匹配度 0 - 1
        :param hwnd: 窗口id
        :param template_image: 需要寻找的模板
        :param to_gray: 是否需要灰度处理
        :param max_cnt: 最大匹配数量
        :param auto_scale: 是否需要进行缩放，参数格式： (min_scale, max_scale, step)
        :param coordinate_change_to_windows: 是否需要将坐标转换为Windows窗口中的坐标，如果需要使用到鼠标时那么就需要转换
        :param result_type: 排序类型
                            0-表示返回匹配度最高的结果
                            1-表示返回最靠左上角的结果
                            2-表示返回最靠右下角的结果
        :return: None 或者 （x, y）
        """
        _windows_cap: PicCapture = self._windows_cap.capture(hwnd)
        if _windows_cap is None:
            return None
        match_result = find_all_template(im_source=_windows_cap.pic_content, im_template=template_image,
                                         threshold=threshold,
                                         edge=edge,
                                         max_cnt=max_cnt,
                                         auto_scale=auto_scale,
                                         to_gray=to_gray)
        if match_result is None or len(match_result) == 0:
            return None
        """
        match_result = [{'result': (951.0, 770.0), 'rectangle': ((933, 752), (933, 788), (969, 752), (969, 788)), 'confidence': 0.9120017886161804}, 
                        {'result': (911.0, 770.0), 'rectangle': ((893, 752), (893, 788), (929, 752), (929, 788)), 'confidence': 0.9051406979560852}, 
                        {'result': (871.0, 770.0), 'rectangle': ((853, 752), (853, 788), (889, 752), (889, 788)), 'confidence': 0.90046226978302}, 
                        {'result': (831.0, 770.0), 'rectangle': ((813, 752), (813, 788), (849, 752), (849, 788)), 'confidence': 0.884774923324585}]
        """
        if result_type == 0:
            # 按置信度降序排列（优先高匹配度）
            match_result.sort(key=lambda x: x['confidence'], reverse=True)
        elif result_type == 1:
            # 按左上角坐标升序排列
            match_result.sort(key=lambda x: x['result'][0])
        elif result_type == 2:
            # 多级排序（先按Y坐标，再按X坐标）
            match_result.sort(key=lambda x: (x['result'][1], x['result'][0]))
        else:
            raise ValueError("result_type参数错误")

        result_match = match_result[0]
        coordinate_x, coordinate_y = result_match['result']
        if coordinate_change_to_windows:
            # 如果需要转换为窗口坐标
            windows_coordinate: tuple = coordinate_change_from_windows(hwnd=hwnd, coordinate=(coordinate_x, coordinate_y))
            coordinate_x, coordinate_y = windows_coordinate
        return coordinate_x, coordinate_y

    def match_multi_one_capture(self, hwnd: int, templates: list, threshold=0.9,
                                to_gray: bool = True, rois: list = None,
                                fallback_full: bool = True) -> Optional[list]:
        """
        只截取一次窗口画面，在同一帧上匹配多个模板。
        相比逐个调用get_windows_image_rect，省掉了重复的窗口截图与大图颜色转换，速度更快。

        :param hwnd: 窗口句柄
        :param templates: 模板图列表(元素可以为None，对应结果为None)
        :param threshold: 匹配度阈值；可以是单个数值，也可以是和 templates 等长的列表
                          (不同元素的判定严格程度不一样时用列表，避免为了一次截图拆成两次)
        :param to_gray: 是否灰度匹配
        :param rois: 每个模板的搜索区域 [(x1,y1,x2,y2) 或 None]，None 表示整图。
                     元素位置稳定时（有缓存坐标）用它把搜索面积从整屏缩到几百像素，
                     单模板匹配能从 30ms 降到 1~2ms，且结果与整屏匹配完全一致
        :param fallback_full: ROI 内没找到时，**在同一帧上**退回整屏再搜一次，
                              保证元素位置变化时不会漏检（不需要二次截图）
        :return: 与templates顺序一致的列表，元素为匹配区域的中心点(窗口客户区图片坐标，未转屏幕坐标)，
                 未匹配到或模板为None时为None；窗口截图失败时整体返回None
        """
        _windows_cap: PicCapture = self._windows_cap.capture(hwnd)
        if _windows_cap is None:
            return None
        if isinstance(threshold, (list, tuple)):
            _thresholds = list(threshold)
        else:
            _thresholds = [threshold] * len(templates)
        _frame = _windows_cap.pic_content
        _results = match_templates_on_frame(_frame, templates,
                                            thresholds=_thresholds, to_gray=to_gray, rois=rois)

        # ROI 未命中的模板，用同一帧整屏再确认一次：位置变了也能找到，不会漏检
        if fallback_full and rois:
            _miss = [i for i, roi in enumerate(rois) if roi is not None and _results[i] is None]
            if _miss:
                _retry = match_templates_on_frame(
                    _frame, [templates[i] for i in _miss],
                    thresholds=[_thresholds[i] for i in _miss], to_gray=to_gray)
                for _i, _r in zip(_miss, _retry):
                    _results[_i] = _r
        return _results

    @staticmethod
    def match_multi_all_rect(source_image: np.ndarray, templates: list,
                             thresholds: list = None,
                             max_cnts: list = None,
                             edges: list = None,
                             to_gray: bool = True,
                             coordinate_change_to_windows: bool = True,
                             hwnd: int = None) -> list:
        """
        在一帧画面上并发匹配多个模板(每个模板可独立指定阈值/最大数量/是否边缘匹配)。

        与逐个调用 get_windows_image_all_rect 的区别：大图只前处理一次，多个模板并行匹配，
        每个模板用的匹配算法和输入图完全相同，所以结果与逐个调用一致。

        :param source_image: 原图(完整图片)
        :param templates: 模板图列表
        :param thresholds: 每个模板的阈值，缺省0.9
        :param max_cnts: 每个模板的最大匹配数量，0 表示不限，缺省0
        :param edges: 每个模板是否做边缘匹配，缺省False
        :param to_gray: 是否灰度匹配
        :param coordinate_change_to_windows: 是否转为窗口坐标
        :param hwnd: 窗口句柄，coordinate_change_to_windows 为 True 且 hwnd 不为空时用于转换坐标
        :return: 与 templates 顺序一致的列表，元素为 [(x, y), ...]，未命中为 None
        """
        raw_results = match_multi_on_frame(source_image, templates,
                                           thresholds=thresholds,
                                           max_cnts=max_cnts,
                                           edges=edges,
                                           to_gray=to_gray)
        all_results: list = []
        for match_result in raw_results:
            if not match_result:
                all_results.append(None)
                continue
            coords: list = []
            for result in match_result:
                coordinate_x, coordinate_y = result['result']
                if coordinate_change_to_windows and hwnd is not None:
                    coordinate_x, coordinate_y = coordinate_change_from_windows(
                        hwnd=hwnd, coordinate=(coordinate_x, coordinate_y))
                coords.append((coordinate_x, coordinate_y))
            all_results.append(coords)
        return all_results

    @staticmethod
    def get_windows_image_all_rect(source_image: np.ndarray, template_image: np.ndarray,
                                   threshold: float = 0.7,
                                   edge: bool = False,
                                   max_cnt: int = 0,
                                   auto_scale: tuple[float, float, float] = None,
                                   to_gray: bool = True,
                                   coordinate_change_to_windows: bool = True,
                                   hwnd: int = None) -> Optional[list]:
        """
        查询所有相似度匹配的坐标，并映射到windows窗口中，此坐标可被鼠标直接使用
        :param source_image: 原图(完整图片)
        :param template_image: 需要查询的图片模板(小图)
        :param threshold: 相似度
        :param edge: 是否支持透明图层
        :param max_cnt: 最大匹配数量
        :param auto_scale: 是否需要缩放匹配
        :param coordinate_change_to_windows: 是否需要转为window坐标
        :param to_gray: 是否需要灰度计算
        :param hwnd: 窗口句柄，用于转换Windows坐标
        :return: None 或者 [(x1, y1), (x2, y2)]
        """

        match_result = find_all_template(im_source=source_image, im_template=template_image,
                                         threshold=threshold,
                                         edge=edge,
                                         max_cnt=max_cnt,
                                         auto_scale=auto_scale,
                                         to_gray=to_gray)
        if match_result is None or len(match_result) == 0:
            return None

        img_result = []
        if coordinate_change_to_windows:
            for result in match_result:
                coordinate_x, coordinate_y = result['result']
                if hwnd is not None:
                    windows_coordinate: tuple = coordinate_change_from_windows(hwnd=hwnd, coordinate=(coordinate_x, coordinate_y))
                    coordinate_x, coordinate_y = windows_coordinate
                img_result.append((coordinate_x, coordinate_y))
        else:
            for result in match_result:
                img_result.append(result['result'])
        return img_result

    @staticmethod
    def get_windows_image_area(bigger_img, smaller_pic,
                               threshold=0.7,
                               edge: bool = False,
                               auto_scale: tuple[float, float, float] = None,
                               to_gray: bool = True,
                               result_type: int = 0, ) -> list[tuple[Any, Any] | float] | None:
        """
        通过模板匹配，返回匹配度最高的4个坐标(非圆心点)
        :param smaller_pic:
        :param bigger_img:
        :param threshold:
        :param edge: 是否边缘计算
        :param auto_scale: 缩放
        :param to_gray: 是否灰度计算
        :param result_type 排序类型
                            0-表示返回匹配度最高的结果
                            1-表示返回最靠左上角的结果
                            2-表示返回最靠右下角的结果
        :return: [(左上角，右上角，左下角，右下角)， 相似度]
        """

        match_result = find_all_template(im_source=bigger_img, im_template=smaller_pic, threshold=threshold, edge=edge,
                                         auto_scale=auto_scale, to_gray=to_gray)
        if len(match_result) == 0 or match_result is None:
            return None
        if result_type == 0:
            # 按置信度降序排列（优先高匹配度）
            match_result.sort(key=lambda x: x['confidence'], reverse=True)
        elif result_type == 1:
            # 按左上角坐标升序排列
            match_result.sort(key=lambda x: x['result'][0])
        elif result_type == 2:
            # 多级排序（先按Y坐标，再按X坐标）
            match_result.sort(key=lambda x: (x['result'][1], x['result'][0]))
        else:
            raise ValueError("result_type参数错误")

        match = match_result[0]
        rect = match['rectangle']
        confidence: float = match['confidence']
        confidence = round(confidence, 2)  # 相似度保留2位小数
        img_result = [(rect[0][0], rect[0][1]),  # 左上角
                      (rect[1][0], rect[1][1]),  # 右上角
                      (rect[2][0], rect[2][1]),  # 左下角
                      (rect[3][0], rect[3][1]),  # 右上角
                      confidence  # 相似度
                      ]
        return img_result
