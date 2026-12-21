# coding: utf-8
"""
鼠标连点：触发键监听 + 点击执行

两种触发模式：
- hold  ：按住触发键期间连点，松开即停（默认，和以前一样）
- toggle：按一下开始持续连点，再按一下停止。
          「一边用 WASD 走路一边连点」必须用这个——hold 模式要求手指一直按在
          触发键上，人跑到键盘上按 WASD 时触发键就松了，连点自然断掉。
- auto  ：完全不需要触发键。任务一启动就一直连点，按「停止执行」或鼠标中键结束。
          想「只连点左键、不按任何触发键、随便按 WASD」就用这个。

为什么不能用"左键自己触发左键连点"：
每次注入的点击在系统看来就是真实鼠标按下/松开，会把自己维护的"按住"状态冲掉，
还会在 toggle 模式下把开关又翻转一次。所以触发键和连点键不能是同一个。

难点与处理办法：
1. 点击走幽灵驱动(硬件级模拟)，系统认为它是真实输入，
   因此自己发出的点击也会触发 pynput 的按下/松开事件，
   会把"物理按住"状态冲掉（模拟的松开被当成物理松开）。
   处理：每次注入点击后设置一段抑制窗口，窗口内到达的事件一律忽略。
   **抑制窗口只作用于鼠标**：我们注入的是鼠标，不会产生键盘事件，
   以前把键盘事件也一起吞掉，导致键盘触发时松开事件丢失、开关按了没反应。
2. 抑制窗口可能吞掉真正的物理松开事件（高频连点时概率不低）。
   处理：每静默检测间隔(默认10次)暂停一拍，用 GetAsyncKeyState 直接读物理状态校验，
   一旦发现已松开立即停止，保证松手后最多多打静默间隔次数的点击。
   该校验只对 hold 模式有意义，toggle 模式没有"物理按住"这回事。
"""
import ctypes
import threading
import time

from pynput import keyboard, mouse

from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse
from Utils.loadResources import MOUSE_BUTTON_CODE, MOUSE_BUTTON_VK


class TriggerMonitor:
    """
    触发键状态监听：维护"当前是否应该连点"

    hold 模式看物理按住状态，toggle 模式看开关状态，对外统一用 is_active()
    """

    # 键盘按键名 -> Windows 虚拟键码（只覆盖常用键，够用即可）
    KEY_VK: dict = {
        "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
        "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
        "SPACE": 0x20, "ENTER": 0x0D, "SHIFT": 0x10, "CTRL": 0x11, "ALT": 0x12,
        "TAB": 0x09, "ESC": 0x1B,
    }

    # 模式常量
    MODE_HOLD: str = "hold"
    MODE_TOGGLE: str = "toggle"
    MODE_AUTO: str = "auto"
    MODES: tuple = (MODE_HOLD, MODE_TOGGLE, MODE_AUTO)

    def __init__(self, trigger_type: str = "mouse",
                 trigger_button: str = "left", trigger_key: str = "F8",
                 mode: str = MODE_HOLD):
        self.trigger_type = trigger_type
        self.trigger_button = trigger_button
        self.trigger_key = (trigger_key or "F8").upper()
        self.mode = mode if mode in self.MODES else self.MODE_HOLD

        self._pressed: bool = False          # hold：物理是否按住
        self._toggled: bool = False          # toggle：开关是否打开
        self._stopped: bool = False          # auto：是否已被强制结束
        self._mouse_suppress_until: float = 0.0
        self._key_suppress_until: float = 0.0
        self._lock = threading.Lock()
        self._listener = None

    # ------------------------------------------------------------------ 生命周期

    def start(self):
        """启动监听（auto 模式不需要任何监听）"""
        if self.mode == self.MODE_AUTO:
            return
        if self.trigger_type == "keyboard":
            self._listener = keyboard.Listener(
                on_press=lambda key: self._on_key(key, True),
                on_release=lambda key: self._on_key(key, False))
        else:
            self._listener = mouse.Listener(on_click=self._on_click)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        """停止监听"""
        try:
            if self._listener is not None:
                self._listener.stop()
        except Exception:
            pass
        self._listener = None

    # ------------------------------------------------------------------ 回调

    def _on_click(self, x, y, button, pressed):
        """鼠标按下/松开"""
        if self.trigger_type != "mouse":
            return
        name = getattr(button, "name", "")
        if name != self.trigger_button:
            return
        if time.time() < self._mouse_suppress_until:
            return  # 自己注入的点击，忽略
        with self._lock:
            if self.mode == self.MODE_TOGGLE:
                # 只在按下那一刻翻转，松开不参与，否则一次按键会开关两次
                if pressed:
                    self._toggled = not self._toggled
            else:
                self._pressed = pressed

    def _on_key(self, key, pressed: bool):
        """键盘按下/松开"""
        if self.trigger_type != "keyboard":
            return
        if self._key_name(key) != self.trigger_key:
            return
        if time.time() < self._key_suppress_until:
            return
        with self._lock:
            if self.mode == self.MODE_TOGGLE:
                if pressed:
                    self._toggled = not self._toggled
            else:
                self._pressed = pressed

    @staticmethod
    def _key_name(key) -> str:
        """把 pynput 的按键对象转成配置里的名字"""
        try:
            if isinstance(key, keyboard.KeyCode) and key.char:
                return key.char.upper()
        except Exception:
            pass
        name = getattr(key, "name", "")
        if name:
            return str(name).upper()
        return str(key).replace("Key.", "").upper()

    # ------------------------------------------------------------------ 状态

    def mark_injected(self, window: float = 0.02):
        """
        标记"刚刚注入了一次鼠标点击"，窗口内到达的鼠标事件视为自己产生的

        只影响鼠标。注入鼠标不会产生键盘事件，键盘就不该被抑制，
        否则键盘触发时按一下开关被吞，表现为"按了没反应"。
        """
        self._mouse_suppress_until = time.time() + max(window, 0.005)

    def mark_injected_key(self, window: float = 0.02):
        """将来若注入键盘事件，用它标记，避免自触发"""
        self._key_suppress_until = time.time() + max(window, 0.005)

    def is_active(self) -> bool:
        """当前是否应该连点（hold 看按住，toggle 看开关，auto 一直点）"""
        with self._lock:
            if self.mode == self.MODE_AUTO:
                return not self._stopped
            if self.mode == self.MODE_TOGGLE:
                return self._toggled
            return self._pressed

    def is_pressed(self) -> bool:
        """兼容旧调用名"""
        return self.is_active()

    def force_release(self):
        """
        强制停下：hold 模式清按住状态，toggle 模式关掉开关，auto 模式标记结束。

        松手检测、达到时长上限、任务停止都走这里。
        """
        with self._lock:
            self._pressed = False
            self._toggled = False
            self._stopped = True

    def physical_state(self) -> bool:
        """
        直接读取操作系统层面的物理按键状态（不受本程序注入影响的前提是：
        此刻距离上一次注入点击已足够久）

        只对 hold 模式有意义；其他模式返回开关状态即可。
        """
        if self.mode != self.MODE_HOLD:
            return self.is_active()
        try:
            if self.trigger_type == "keyboard":
                vk = self.KEY_VK.get(self.trigger_key)
                if vk is None:
                    vk = ord(self.trigger_key[0]) if self.trigger_key else None
                if vk is None:
                    return False
            else:
                vk = MOUSE_BUTTON_VK.get(self.trigger_button)
                if vk is None:
                    return False
            # 最高位为1表示当前按下
            return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False


class AutoClickerOperator:
    """鼠标连点的操作封装"""

    # 每次点击后忽略自身事件的窗口(秒)
    INJECT_WINDOW: float = 0.02
    # 静默校验前的等待(秒)，等自身注入的事件消散
    SILENT_GAP: float = 0.08

    def __init__(self, log_callback=None):
        self.mouse = SetGhostMouse()
        self.log = log_callback if log_callback is not None else (lambda msg: None)
        self.monitor: TriggerMonitor = None

    def build_monitor(self, trigger_type: str, trigger_button: str, trigger_key: str,
                      mode: str = TriggerMonitor.MODE_HOLD) -> TriggerMonitor:
        """创建并启动触发监听"""
        self.monitor = TriggerMonitor(trigger_type, trigger_button, trigger_key, mode)
        self.monitor.start()
        return self.monitor

    # 鼠标键 -> (按下, 释放, 单击) 方法名
    MOUSE_METHODS: dict = {
        1: ("press_mouse_left_button", "release_mouse_left_button", "click_mouse_left_button"),
        2: ("press_mouse_middle_button", "release_mouse_middle_button", "click_mouse_middle_button"),
        3: ("press_mouse_right_button", "release_mouse_right_button", "click_mouse_right_button"),
    }

    def click(self, button: str = "left", hold: float = 0.0) -> bool:
        """
        执行一次点击
        :param button: left/middle/right
        :param hold: 按下保持时长(秒)。0 表示用驱动默认的按下释放(内部有随机按压延时)
        """
        code = MOUSE_BUTTON_CODE.get(button, 1)
        press_name, release_name, click_name = self.MOUSE_METHODS.get(code, self.MOUSE_METHODS[1])
        try:
            if hold > 0:
                getattr(self.mouse, press_name)()
                time.sleep(hold)
                getattr(self.mouse, release_name)()
            else:
                # 按下与释放之间有驱动默认的随机延时，游戏识别更稳
                getattr(self.mouse, click_name)()
            return True
        except Exception as e:
            self.log(f"点击失败: {e}")
            return False

    def inject_click(self, button: str = "left", hold: float = 0.0) -> bool:
        """注入一次点击，并标记抑制窗口避免自己的事件污染触发状态"""
        ok = self.click(button, hold)
        if self.monitor is not None:
            self.monitor.mark_injected(self.INJECT_WINDOW)
        return ok

    def release_all(self):
        """松开所有鼠标键，避免停止时卡住按键"""
        try:
            self.mouse.release_all_mouse_button()
        except Exception:
            pass
