"""
狭路相逢自动报名/退出
流程: 点击"我的战斗"入口 -> 点击"狭路相逢" -> 点击"匹配战斗" ->
      等待弹出图标并点击 -> 点击"确定"进入 -> 等待场景加载 10 秒 -> 随机等待 5-10 秒 ->
      点击"退出" -> 点击"确定"确认退出 -> 等待场景传送 10 秒

多开: 每个窗口有独立的状态机(step)，任务线程每次只推进一个窗口的一小步。
      识别用窗口客户区的 BitBlt 后台截图(和团练一致)，不依赖窗口在前台，
      因此等弹窗、点按钮前的"看一眼"都不会抢焦点；只有真的要点下去的那一刻
      才把目标窗口切到前台，避免多开时屏幕被来回拉扯。
      截图若取不到内容(窗口被完全遮挡/最小化)，会自动退回"先切前台再识别"。

注意:
1. 模板图必须与 find_all_template 内部处理后的源图保持相同的通道顺序,
   否则彩色匹配会因 BGR/RGB 通道错位而失败。这里统一把模板转成 RGB。
2. 匹配统一使用灰度模式(更快、对色差更稳),与项目内其他功能保持一致。
"""
import ctypes
import os
import random
import time

import cv2
import numpy as np
from numpy import fromfile

from DeskFunc.TaskBussinese.commonOperations import CommonOperations
from Utils.FindWindowsImage import WindowsHandle, WindowsCapture, FindWindowsImageTemplate
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse
from Utils.projectPath import PathUtil


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _load_pic(img_path: str) -> np.ndarray:
    """
    加载模板图,并统一转换为 3 通道 RGB。

    find_all_template 内部会把窗口截图转成 RGB 后再匹配,而模板图不会做同样处理,
    因此这里主动把模板转成 RGB,保证两者通道顺序一致(彩色/灰度匹配都正确)。

    :param img_path: 图片路径
    :return: RGB 3通道 ndarray,失败返回 None
    """
    try:
        if not os.path.exists(img_path):
            return None
        img = cv2.imdecode(fromfile(img_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
        # 统一通道数
        if len(img.shape) == 2:
            bgr = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        elif img.shape[2] == 4:
            # 带透明通道的图:把透明区域合成到黑色背景上,再转 3 通道
            alpha = img[:, :, 3:4].astype(np.float32) / 255.0
            bgr = (img[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)
        else:
            bgr = img
        # find_all_template 内部源图做了 BGR->RGB
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    except Exception:
        return None


class XiaLuXiangFeng:
    """狭路相逢业务操作"""

    # 匹配阈值
    THRESHOLD: float = 0.85

    # 绕行移动时,目标点向右偏移的像素(要移出菜单列表的宽度)
    DETOUR_DX: int = 110

    # "对手拒绝比赛"提示在屏幕上会停留几秒，同一提示只处理一次，避免原地空转
    REJECT_COOLDOWN: float = 3.0

    def __init__(self, log_callback=None):
        self.windows_opt = WindowsHandle()
        self.windows_cap = WindowsCapture()
        self.windows_find = FindWindowsImageTemplate()
        self.common_options = CommonOperations()
        self.log = log_callback if log_callback is not None else (lambda msg: None)

        base_dir = PathUtil().get_path_from_resources("ImageTemplate/PicXiaLuXiangFeng")
        self.missing_pics: list = []

        def _try_load(name: str, required: bool = True, fallback: str = None) -> np.ndarray:
            img = _load_pic(os.path.join(base_dir, name))
            if img is None and fallback:
                # 回退到项目里已有的同款素材
                img = _load_pic(PathUtil().get_path_from_resources(fallback))
            if img is None and required:
                self.missing_pics.append(name)
            return img

        self.pic_my_fight = _try_load("pic_my_fight.png",
                                      fallback="ImageTemplate/PicMyFight/我的战斗.png")  # 我的战斗
        self.pic_xia_lu = _try_load("pic_xia_lu.png")               # 狭路相逢
        self.pic_match_fight = _try_load("pic_match_fight.png")     # 匹配战斗
        self.pic_click_icon = _try_load("pic_click_icon.png")       # 弹出的图标
        self.pic_confirm = _try_load("pic_confirm.png")             # 确定进入
        self.pic_confirm2 = _try_load("pic_confirm2.png")           # 确定退出
        self.pic_quit = _try_load("pic_quit.png")                   # 退出
        # "对手拒绝比赛,请快速重新报名匹配"提示(可选:缺失时只跳过重新匹配检测)
        self.pic_rematch = _try_load("pic_rematch.png", required=False)
        # "取消匹配"按钮(可选): 有它说明还在匹配队列里，不用重新报名
        self.pic_cancel_match = _try_load("pic_cancel_match.png", required=False)

        # 必需模板齐全才认为功能可用
        self.available: bool = not self.missing_pics

        # 点击延时(由任务线程写入)
        self.click_before_delay: float = 0.05
        self.click_after_delay: float = 0.12

        # 每个窗口自己的流程状态: 多开时两个窗口各自推进,互不干扰
        # {hwnd: {"phase": 阶段, "until": 该阶段的下一个时间点, "fails": 连续失败次数, "rematch": 重匹配次数}}
        self._states: dict = {}

    # 场景切换的读条等待(秒): 进入战斗场景后、退出战斗后各等 10 秒，
    # 这段时间按钮点不到，等待期间任务线程会去服务另一个窗口。
    SCENE_ENTER_WAIT: float = 10.0
    SCENE_EXIT_WAIT: float = 10.0

    # 阶段常量
    PHASE_IDLE = "idle"                     # 准备报名
    PHASE_TAB = "tab"                       # 点"狭路相逢"
    PHASE_MATCH = "match"                   # 点"匹配战斗"
    PHASE_POPUP = "popup"                   # 等匹配弹窗
    PHASE_ENTER = "enter"                   # 点"确定"进入
    PHASE_SCENE_LOAD = "scene_load"         # 进入后的场景读条(10s)
    PHASE_IN_MATCH = "in_match"             # 场内等待 5-10s
    PHASE_CHECK_SCENE = "check_scene"       # 确认是否已在场景中
    PHASE_QUIT = "quit"                     # 点"退出"
    PHASE_CONFIRM_QUIT = "confirm_quit"     # 点"确定"退出
    PHASE_EXIT_LOAD = "exit_load"           # 退出后的场景传送(10s)

    # 纯等待阶段: 整段只需要等时间，不截图也不点击，
    # 任务线程在这些阶段不需要把窗口切到前台，可以一直待在后台。
    WAIT_PHASES = frozenset({PHASE_SCENE_LOAD, PHASE_IN_MATCH, PHASE_EXIT_LOAD})

    # 需要截图探测的阶段的最短轮询间隔(秒)。
    # 这些阶段原本每轮循环(0.3s)都截一次图，多开时会造成非常频繁的切屏，
    # 按下面的间隔节流后切屏次数可以降一个数量级，识别延迟仍可接受。
    POLL_INTERVALS = {
        PHASE_POPUP: 0.5,          # 等匹配弹窗: 图标会一直停留，半秒探测一次足够
        PHASE_ENTER: 0.4,          # 点"确定"进入
        PHASE_CHECK_SCENE: 0.5,    # 确认是否已在场景中
        PHASE_QUIT: 0.4,           # 点"退出"
        PHASE_CONFIRM_QUIT: 0.4,   # 点"确定"退出
    }

    def _state(self, hwnd: int) -> dict:
        state = self._states.get(hwnd)
        if state is None:
            state = {"phase": self.PHASE_IDLE, "until": 0.0, "fails": 0,
                     "rematch": 0, "next_poll": 0.0,
                     "reject_cooldown": 0.0, "rejoin_fails": 0}
            self._states[hwnd] = state
        return state

    def next_event_at(self, hwnd: int) -> float:
        """该窗口下一次需要处理的时间戳，任务线程据此决定睡多久，避免空转切屏"""
        state = self._state(hwnd)
        now = time.time()
        if state["phase"] in self.WAIT_PHASES:
            return max(state["until"], now)
        if state.get("poll_phase") == state["phase"]:
            poll = state.get("next_poll", 0.0)
            if poll > now:
                return poll
        return now

    def is_waiting(self, hwnd: int, horizon: float = 1.0) -> bool:
        """
        该窗口此刻是否"没事可做"，可以把前台让给别的窗口。

        :param horizon: 多久之内没有动作就算可以让(秒)
        """
        state = self._state(hwnd)
        now = time.time()
        if state["phase"] in self.WAIT_PHASES:
            return True
        if state["phase"] == self.PHASE_POPUP:
            # 等匹配弹窗：到轮询点了就去后台看一眼(截图不切屏)，没到点就让出前台
            return now < state.get("next_poll", 0.0)
        return self.next_event_at(hwnd) - now > horizon

    def reset_state(self, hwnd: int = None) -> None:
        """复位流程状态(开始新任务时调用;传 hwnd 只复位该窗口)"""
        if hwnd is None:
            self._states.clear()
        else:
            self._states.pop(hwnd, None)

    # ------------------------------------------------------------------ 基础操作

    def _capture_frame(self, hwnd: int):
        """
        后台截取窗口内容(不抢焦点)。
        全黑/纯色帧视为无效: 窗口被完全遮挡或最小化时截图拿不到内容。
        """
        cap = self.windows_cap.capture(hwnd)
        if cap is None:
            return None
        frame = cap.pic_content
        # 只看 RGB：BGRA 的 alpha 恒为 255，带上它永远判不出黑屏
        if self.windows_cap.frame_is_blank(frame):
            return None
        return frame

    def _find_pos(self, hwnd: int, template: np.ndarray, threshold: float = None) -> tuple:
        """
        查找模板,返回可直接给鼠标使用的屏幕坐标;未找到返回 None。

        识别走的是窗口客户区的 BitBlt 截图(和团练一致)，不依赖窗口是否在前台，
        所以多开时不需要为了"看一眼"就把窗口切来切去。
        只有当截图本身取不到内容(窗口被完全遮挡/最小化)时，才退回先切前台再识别。
        """
        if template is None:
            return None
        th = threshold if threshold is not None else self.THRESHOLD

        pos = self.windows_find.get_windows_image_rect(
            hwnd, template, threshold=th,
            to_gray=True, coordinate_change_to_windows=True)
        if pos is not None:
            return pos

        # 没找到：确认不是"后台截图拿到黑屏"，是的话切前台重试一次
        if self._capture_frame(hwnd) is not None:
            return None
        if not self.windows_opt.activate_windows(hwnd):
            return None
        return self.windows_find.get_windows_image_rect(
            hwnd, template, threshold=th,
            to_gray=True, coordinate_change_to_windows=True)

    def _still_matching(self, hwnd: int) -> bool:
        """
        判断当前是否还在匹配队列里。

        最可靠的是"取消匹配"按钮：匹配中它会出现在"匹配战斗"的位置上。
        没有这张素材时退回用"狭路相逢"面板判断：
        面板还开着却找不到"匹配战斗"，说明那个位置已经是"取消匹配"，仍在队列中。
        """
        if self.pic_cancel_match is not None:
            return self._find_pos(hwnd, self.pic_cancel_match) is not None
        if self._find_pos(hwnd, self.pic_match_fight) is not None:
            return False
        return self._find_pos(hwnd, self.pic_xia_lu) is not None

    def _handle_reject(self, hwnd: int, state: dict, now: float) -> bool:
        """
        处理"由于您的对手拒绝参加比赛…"提示。

        以前的做法是一看到提示就去点"匹配战斗"，点不到也不重开面板，
        提示停留的几秒里会反复空转，匹配就卡住了。
        现在先判断还在不在队列里：还在就继续等；已经掉出队列才重新报名。

        :return: True 表示本步已经处理了提示，调用方直接返回
        """
        if self.pic_rematch is None:
            return False
        # 提示文字会在屏幕上停留几秒，同一个提示只处理一次
        if now < state.get("reject_cooldown", 0.0):
            return False
        if self._find_pos(hwnd, self.pic_rematch) is None:
            return False

        state["reject_cooldown"] = now + self.REJECT_COOLDOWN
        state["rematch"] += 1
        self.log(f"对手拒绝参加比赛(第 {state['rematch']} 次)")

        if self._still_matching(hwnd):
            self.log("仍在匹配队列中，继续等待对手")
            state["until"] = now + 60.0
            return True

        # 已经掉出队列：先试试点"匹配战斗"，点不到就重新走一遍报名流程
        if self._find_and_click(hwnd, self.pic_match_fight):
            self.log("已重新点击“匹配战斗”")
            state["rejoin_fails"] = 0
            state["until"] = now + 60.0      # 重新报名后重新给 60 秒等对手
        else:
            state["rejoin_fails"] = state.get("rejoin_fails", 0) + 1
            self.log(f"未找到“匹配战斗”按钮(第 {state['rejoin_fails']} 次)，重新打开面板报名")
            state["phase"] = self.PHASE_IDLE
            state["until"] = now + 0.8
        return True

    def _find_and_click(self, hwnd: int, template: np.ndarray,
                        threshold: float = None, detour: bool = False) -> bool:
        """查找模板并点击;detour=True 时使用绕行移动,避免鼠标直线滑过其他菜单项"""
        pos = self._find_pos(hwnd, template, threshold)
        if pos is None:
            return False
        if detour:
            # 绕行会真实移动鼠标，必须先把这个窗口切到前台，
            # 否则鼠标会划过当前显示在屏幕上的另一个窗口。
            if not self.windows_opt.activate_windows(hwnd):
                return False
            self._move_detour_to(pos)
        ok = self.common_options.mouse_click_pos(
            hwnd, pos, 0,
            before_delay=self.click_before_delay,
            after_delay=self.click_after_delay)
        if not ok:
            self.log(f"窗口{hwnd} 激活失败，本次点击未执行")
        return ok

    def _move_detour_to(self, target: tuple) -> None:
        """
        绕行移动: 先从当前位置水平右移到目标右侧的空白通道,
        再垂直移动到目标高度,最后短距离横移到目标点。
        避免从"我的战斗"直线移向"狭路相逢"时斜穿菜单列表、误碰到"我的江湖"等选项。
        """
        pt = _POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        tx, ty = int(target[0]), int(target[1])
        gx = tx + self.DETOUR_DX
        mouse = SetGhostMouse()
        mouse.move_mouse_to(gx, pt.y)   # 水平右移(与当前同高,不扫过列表其他项)
        time.sleep(0.08)
        mouse.move_mouse_to(gx, ty)     # 垂直移动(在菜单右侧空白区)
        time.sleep(0.08)
        mouse.move_mouse_to(tx, ty)     # 同行短横移到目标
        time.sleep(0.05)

    def _wait_and_click(self, hwnd: int, template: np.ndarray, timeout: float = 5.0,
                        interval: float = 0.3, threshold: float = None,
                        detour: bool = False) -> bool:
        """在超时时间内持续查找模板,找到后立刻点击"""
        if template is None:
            return False
        start = time.time()
        while time.time() - start < timeout:
            if self._find_and_click(hwnd, template, threshold, detour=detour):
                return True
            time.sleep(interval)
        return False

    # ------------------------------------------------------------------ 各步骤

    def click_my_fight(self, hwnd: int) -> bool:
        """
        点击游戏界面上的"我的战斗"入口(不需要快捷键)
        """
        return self._find_and_click(hwnd, self.pic_my_fight)

    def click_xia_lu_xiang_feng(self, hwnd: int, timeout: float = 3.0) -> bool:
        """点击"狭路相逢"(面板未打开时会等待出现);使用绕行移动避免碰到"我的江湖" """
        return self._wait_and_click(hwnd, self.pic_xia_lu, timeout=timeout, detour=True)

    def click_match_fight(self, hwnd: int, timeout: float = 5.0) -> bool:
        """点击"匹配战斗" """
        return self._wait_and_click(hwnd, self.pic_match_fight, timeout=timeout)

    def click_popup_icon(self, hwnd: int, timeout: float = 6.0) -> bool:
        """等待并点击弹出的图标"""
        return self._wait_and_click(hwnd, self.pic_click_icon, timeout=timeout)

    def wait_popup_with_rematch(self, hwnd: int, timeout: float = 60.0,
                                interval: float = 0.4) -> bool:
        """
        等待匹配弹窗图标;期间检测"由于您的对手拒绝参加比赛…"提示。

        提示出现后先判断还在不在匹配队列里：还在就继续等(系统会自动重新排队)，
        已经掉出队列才重新点"匹配战斗"报名。
        :return: 是否成功等到并点击了弹窗图标
        """
        start = time.time()
        state = self._state(hwnd)
        while time.time() - start < timeout:
            # 优先找弹窗图标
            if self._find_and_click(hwnd, self.pic_click_icon):
                if state.get("rematch"):
                    self.log(f"重新匹配第 {state['rematch']} 次后收到弹窗")
                return True
            # 检测"对手拒绝参加比赛"提示：还在队列里就继续等，掉出队列才重新报名
            if self._handle_reject(hwnd, state, time.time()):
                state["until"] = time.time() + timeout
            time.sleep(interval)
        if state.get("rematch"):
            self.log(f"等待弹窗超时(期间重新匹配 {state['rematch']} 次)")
        return False

    def click_confirm_enter(self, hwnd: int, timeout: float = 6.0) -> bool:
        """点击"确定"进入战斗"""
        return self._wait_and_click(hwnd, self.pic_confirm, timeout=timeout)

    @staticmethod
    def wait_in_match(min_seconds: float = 5.0, max_seconds: float = 10.0) -> None:
        """进入后随机等待5-10秒"""
        time.sleep(random.uniform(min_seconds, max_seconds))

    def click_quit(self, hwnd: int, timeout: float = 6.0) -> bool:
        """点击"退出"按钮"""
        return self._wait_and_click(hwnd, self.pic_quit, timeout=timeout)

    def click_confirm_quit(self, hwnd: int, timeout: float = 6.0) -> bool:
        """点击"确定"确认退出"""
        return self._wait_and_click(hwnd, self.pic_confirm2, timeout=timeout)

    # ------------------------------------------------------------------ 分步流程

    def step(self, hwnd: int) -> str:
        """
        推进该窗口一小步(不阻塞、不长睡),让多开时两个窗口可以像团练那样交替操作。

        :return: "busy"   本步处理完，等下一轮继续
                 "done"   完整跑完一轮(报名->进场景->退出->传送结束)
                 "failed" 本步判定这一轮失败，稍后重试
        """
        state = self._state(hwnd)
        now = time.time()
        phase = state["phase"]

        # 截图探测阶段节流: 未到下次轮询时间就直接返回，不截图、不切屏
        interval = self.POLL_INTERVALS.get(phase)
        if interval:
            # poll_phase 保证切换阶段后立刻重新计时，不会沿用上一阶段的间隔
            if state.get("poll_phase") == phase and now < state.get("next_poll", 0.0):
                return "busy"
            state["poll_phase"] = phase
            state["next_poll"] = now + interval

        # ---------------- 报名阶段 ----------------
        if phase == self.PHASE_IDLE:
            # 刚被对手拒绝过：如果系统已经把我们放回队列，就别再点一遍报名
            if state.get("rematch") and self._still_matching(hwnd):
                self.log("已在匹配队列中，继续等待对手")
                state["phase"] = self.PHASE_POPUP
                state["until"] = now + 60.0
                return "busy"
            # 点击"我的战斗"打开面板；找不到也继续，面板可能已经开着
            if self._find_and_click(hwnd, self.pic_my_fight):
                self.log("已点击“我的战斗”入口")
            state["phase"] = self.PHASE_TAB
            state["until"] = now + 0.4
            state["fails"] = 0
            return "busy"

        if phase == self.PHASE_TAB:
            if now < state["until"]:
                return "busy"
            if self._find_and_click(hwnd, self.pic_xia_lu, detour=True):
                self.log("已点击“狭路相逢”")
                state["phase"] = self.PHASE_MATCH
                state["until"] = now + 0.4
                state["fails"] = 0
                return "busy"
            state["fails"] += 1
            if state["fails"] >= 3:
                self.log("未找到“狭路相逢”入口，重新打开面板")
                state["phase"] = self.PHASE_IDLE
                state["until"] = now + 1.0
                return "failed"
            state["until"] = now + 0.6
            return "busy"

        if phase == self.PHASE_MATCH:
            if now < state["until"]:
                return "busy"
            if self._find_and_click(hwnd, self.pic_match_fight):
                self.log("已点击“匹配战斗”,进入匹配等待")
                state["phase"] = self.PHASE_POPUP
                state["until"] = now + 60.0   # 等对手，最长 60 秒
                state["fails"] = 0
                state["rematch"] = 0
                state["rejoin_fails"] = 0
                state["reject_cooldown"] = 0.0
                return "busy"
            state["fails"] += 1
            if state["fails"] >= 3:
                self.log("未找到“匹配战斗”按钮，重新打开面板")
                state["phase"] = self.PHASE_IDLE
                state["until"] = now + 1.0
                return "failed"
            state["until"] = now + 0.6
            return "busy"

        # ---------------- 比赛阶段 ----------------
        if phase == self.PHASE_POPUP:
            if self._find_and_click(hwnd, self.pic_click_icon):
                if state["rematch"]:
                    self.log(f"重新匹配第 {state['rematch']} 次后收到弹窗")
                self.log("已点击匹配弹窗图标")
                state["phase"] = self.PHASE_ENTER
                state["until"] = now + 6.0
                state["fails"] = 0
                state["rejoin_fails"] = 0
                return "busy"
            # 对手拒绝参加比赛：先判断是"还在队列里"还是"已经掉出队列"
            if self._handle_reject(hwnd, state, now):
                return "busy"
            if now > state["until"]:
                if state["rematch"]:
                    self.log(f"等待弹窗超时(期间重新匹配 {state['rematch']} 次)")
                else:
                    self.log("未等到匹配弹窗图标,检查是否已在场景中")
                state["phase"] = self.PHASE_CHECK_SCENE
                state["until"] = now + 3.0
            return "busy"

        if phase == self.PHASE_ENTER:
            if self._find_and_click(hwnd, self.pic_confirm):
                self.log(f"已确认进入，等待场景加载 {self.SCENE_ENTER_WAIT:.0f} 秒")
                state["phase"] = self.PHASE_SCENE_LOAD
                state["until"] = now + self.SCENE_ENTER_WAIT
                return "busy"
            if now > state["until"]:
                self.log("未找到“确定”按钮(进入),检查是否已在场景中")
                state["phase"] = self.PHASE_CHECK_SCENE
                state["until"] = now + 3.0
            return "busy"

        if phase == self.PHASE_SCENE_LOAD:
            if now >= state["until"]:
                wait_seconds = random.uniform(5.0, 10.0)
                self.log(f"场景加载完成,场内等待 {wait_seconds:.0f} 秒")
                state["phase"] = self.PHASE_IN_MATCH
                state["until"] = now + wait_seconds
            return "busy"

        if phase == self.PHASE_IN_MATCH:
            if now >= state["until"]:
                self.log("等待结束,准备退出")
                state["phase"] = self.PHASE_QUIT
                state["until"] = now + 6.0
            return "busy"

        if phase == self.PHASE_CHECK_SCENE:
            if self._find_and_click(hwnd, self.pic_quit):
                self.log("检测到已在场景中,准备退出")
                state["phase"] = self.PHASE_CONFIRM_QUIT
                state["until"] = now + 6.0
                return "busy"
            if now > state["until"]:
                # 还没进场景，回去继续等弹窗
                state["phase"] = self.PHASE_POPUP
                state["until"] = now + 60.0
            return "busy"

        if phase == self.PHASE_QUIT:
            if self._find_and_click(hwnd, self.pic_quit):
                self.log("已点击“退出”")
                state["phase"] = self.PHASE_CONFIRM_QUIT
                state["until"] = now + 6.0
                return "busy"
            if now > state["until"]:
                self.log("未找到“退出”按钮,重新确认场景状态")
                state["phase"] = self.PHASE_CHECK_SCENE
                state["until"] = now + 3.0
            return "busy"

        if phase == self.PHASE_CONFIRM_QUIT:
            if self._find_and_click(hwnd, self.pic_confirm2):
                self.log(f"已确认退出，等待场景传送 {self.SCENE_EXIT_WAIT:.0f} 秒")
                state["phase"] = self.PHASE_EXIT_LOAD
                state["until"] = now + self.SCENE_EXIT_WAIT
                return "busy"
            if now > state["until"]:
                self.log("未找到“确定”按钮(确认退出),重新确认场景状态")
                state["phase"] = self.PHASE_CHECK_SCENE
                state["until"] = now + 3.0
            return "busy"

        if phase == self.PHASE_EXIT_LOAD:
            if now >= state["until"]:
                self.log("场景传送完成,本轮结束")
                self.reset_state(hwnd)
                return "done"
            return "busy"

        # 未知状态兜底
        self.reset_state(hwnd)
        return "busy"

    def run_one_round(self, hwnd: int) -> bool:
        """兼容旧接口：一直推进该窗口，直到一轮结束(会阻塞，多开请用 step)"""
        while True:
            result = self.step(hwnd)
            if result == "done":
                return True
            if result == "failed":
                return False
            time.sleep(0.2)
