"""
任务栏按钮闪烁(闪黄/闪橙)的抑制工具

游戏在"匹配成功、等你点确认进入"这类需要玩家注意的时刻，会让自己的窗口请求前台，
或者直接调用 FlashWindowEx 让任务栏按钮闪黄提醒玩家切回游戏。
脚本会自动把确认框点掉，不需要这个提醒；多开时窗口一直留在后台，
这个闪黄就会一直挂在任务栏上，所以这里主动用 FLASHW_STOP 把它清掉。
"""
import ctypes
from ctypes import wintypes

# WinUser.h 里 FlashWindowEx 的 dwFlags
FLASHW_STOP = 0x00000000        # 停止闪烁，恢复原来的标题栏/任务栏状态
FLASHW_CAPTION = 0x00000001
FLASHW_TRAY = 0x00000002
FLASHW_ALL = FLASHW_CAPTION | FLASHW_TRAY
FLASHW_TIMER = 0x00000004
FLASHW_TIMERNOFG = 0x0000000C   # 一直闪，直到窗口回到前台


class FLASHWINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("hwnd", wintypes.HWND),
        ("dwFlags", wintypes.DWORD),
        ("uCount", wintypes.UINT),
        ("dwTimeout", wintypes.DWORD),
    ]


_user32 = ctypes.windll.user32
try:
    _user32.FlashWindowEx.argtypes = [ctypes.POINTER(FLASHWINFO)]
    _user32.FlashWindowEx.restype = wintypes.BOOL
except Exception:
    pass


def stop_taskbar_flash(hwnd: int) -> bool:
    """
    清掉指定窗口在任务栏上的闪烁高亮。

    注意: FlashWindowEx 的返回值表示"调用前窗口标题是否处于激活状态"，
    不是"是否正在闪烁"，所以这里只用它判断调用是否成功，不能当成闪烁状态。
    """
    if not hwnd:
        return False
    try:
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, FLASHW_STOP, 0, 0)
        _user32.FlashWindowEx(ctypes.byref(info))
        return True
    except Exception:
        return False
