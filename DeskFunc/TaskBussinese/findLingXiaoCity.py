"""
凌霄城单人挑战 —— 识别与动作层

玩法（官方规则）:
    凌霄城武师处报名 → 选一个门派势力 → 传送进挑战场景 → 点挑战管理员开打
    → 每个势力 6 个 BOSS 逐关变强 → 击杀/超时/死亡/走出区域即结算
    → 每周每个势力限一次，共十大门派，奖励修为/傲仙玥/身份称号。

本模块只做两件事:
    1. 识别: 对话框、十个门派徽记("已挑战过"叠加判定)、战斗血条与结算界面。
       所有识别都是"一次后台截图 + 多模板并发匹配",不抢焦点。
    2. 动作: 全部走幽灵键鼠(gbild64.dll)。鼠标按客户区坐标换算成屏幕坐标后点击,
       键盘用按键名路由,和"每日演练/挑战点兑换"用的是同一套驱动封装。

注意:
    1. 模板图必须与 find_all_template 内部的源图通道顺序一致,这里统一转 RGB。
    2. 匹配统一走灰度,速度快且对画质差异更稳,与项目内其它功能保持一致。
    3. 模板图缺失时不在导入期抛异常,而是收集到 missing_pics,由线程决定是整体不可用
       还是降级为"只报名不打"(战斗素材缺失时)。
"""
import os
import time
from typing import Optional

import cv2
import numpy as np
from numpy import fromfile

from DeskFunc.TaskBussinese.commonOperations import CommonOperations
from Utils.FindWindowsImage import WindowsHandle, WindowsCapture, FindWindowsImageTemplate, PicCapture
from Utils.ImageUtils.FindImageTemplate import match_templates_on_frame
from Utils.ImageUtils.MonitorDisplay import coordinate_change_from_windows
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostBoards, SetGhostMouse
from Utils.loadResources import GetConfig, LINGXIAO_SECT_LIST


def _load_pic(img_path: str) -> Optional[np.ndarray]:
    """
    加载模板图并统一转为 3 通道 RGB。

    find_all_template 内部会把窗口截图 BGR->RGB 后再匹配，模板若保持 BGR 会出现通道错位，
    因此这里主动转成 RGB。透明图先合成到黑底。
    """
    try:
        if not img_path or not os.path.exists(img_path):
            return None
        img = cv2.imdecode(fromfile(img_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
        if len(img.shape) == 2:
            bgr = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        elif img.shape[2] == 4:
            alpha = img[:, :, 3:4].astype(np.float32) / 255.0
            bgr = (img[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)
        else:
            bgr = img
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    except Exception:
        return None


class LingXiaoCity:
    """凌霄城单人挑战业务操作"""

    # 一般界面元素的匹配阈值
    THRESHOLD: float = 0.85
    # 门派徽记阈值：十张图长得相近(都是圆形徽章)，放宽到 0.88 减少互相误判
    SECT_THRESHOLD: float = 0.88
    # "已挑战过"标记的判定阈值
    DONE_THRESHOLD: float = 0.82
    # 在徽记周围多大范围内找"已挑战过"(客户区像素)
    DONE_DX: int = 340
    DONE_DY: int = 40

    # 判断"能不能开跑"必须有的图
    CORE_PICS: tuple = ("dialog_anchor", "btn_challenge", "btn_compete", "btn_quit")
    # 想打怪还必须有的图
    COMBAT_PICS: tuple = ("in_fight", "hp_full", "hp_low", "boss_dead", "win", "settle_done")
    # 连续多少次技能键发不出去就判定"按键链路断了"，停手而不是盲打完超时
    KEY_FAIL_LIMIT: int = 8

    # 缺图提示用的中文名
    PIC_LABELS: dict = {
        "dialog_anchor": "武师对话框锚点",
        "already_done": "已挑战过标记",
        "btn_challenge": "我要挑战",
        "btn_compete": "技艺比拼",
        "btn_quit": "退出",
        "no_points": "挑战点不足",
        "in_fight": "进入战斗",
        "hp_full": "目标血条-满",
        "hp_low": "目标血条-低",
        "boss_dead": "对象已死亡",
        "win": "战斗胜利",
        "settle_done": "完成挑战",
        "claim": "领取奖励",
    }

    # 进场景/读条的等待上限(秒)
    SPAWN_TIMEOUT: float = 45.0
    # 结算界面出现后等待动画结束
    SETTLE_STABLE: float = 0.6

    def __init__(self, log_callback=None):
        self._cap = WindowsCapture()
        self._win = WindowsHandle()
        self._find = FindWindowsImageTemplate()
        self.common_options = CommonOperations()

        self._log_callback = log_callback

        # 点击/按键延时,由线程按档位写入
        self.click_before_delay: float = 0.05
        self.click_after_delay: float = 0.15

        _pic = GetConfig().get_lingxiao_city_pic()
        self.missing_pics: list = []

        self.pic_dialog: Optional[np.ndarray] = self._load("dialog_anchor", _pic.dialog_anchor)
        self.pic_done: Optional[np.ndarray] = self._load("already_done", _pic.already_done)
        self.pic_challenge: Optional[np.ndarray] = self._load("btn_challenge", _pic.btn_challenge)
        self.pic_compete: Optional[np.ndarray] = self._load("btn_compete", _pic.btn_compete)
        self.pic_quit: Optional[np.ndarray] = self._load("btn_quit", _pic.btn_quit)
        self.pic_no_points: Optional[np.ndarray] = self._load("no_points", _pic.no_points)
        self.pic_in_fight: Optional[np.ndarray] = self._load("in_fight", _pic.in_fight)
        self.pic_hp_full: Optional[np.ndarray] = self._load("hp_full", _pic.hp_full)
        self.pic_hp_low: Optional[np.ndarray] = self._load("hp_low", _pic.hp_low)
        self.pic_boss_dead: Optional[np.ndarray] = self._load("boss_dead", _pic.boss_dead)
        self.pic_win: Optional[np.ndarray] = self._load("win", _pic.win)
        self.pic_settle: Optional[np.ndarray] = self._load("settle_done", _pic.settle_done)
        self.pic_claim: Optional[np.ndarray] = self._load("claim", _pic.claim)

        # 门派键名 -> 模板
        self.sect_pics: dict = {}
        self.sect_names: dict = dict(LINGXIAO_SECT_LIST)
        for _key, _name in LINGXIAO_SECT_LIST:
            _img = self._load(f"sect_{_key}", getattr(_pic, f"sect_{_key}"))
            if _img is not None:
                self.sect_pics[_key] = _img

        # 战斗素材是否齐全(缺了只能报名,不能打)
        self.combat_available: bool = all(
            getattr(self, _attr_of(_key)) is not None for _key in self.COMBAT_PICS
        )
        # 核心素材齐全才能启动
        self.available: bool = (all(getattr(self, _attr_of(_k)) is not None for _k in self.CORE_PICS)
                                and bool(self.sect_pics))

        # 按键失败计数/限流：战斗循环每 0.6 秒按一次，失败不能每次都刷屏
        self._key_fail_count: int = 0
        self._last_key_warn: float = 0.0

    # ------------------------------------------------------------------ 基础

    def _load(self, name: str, path: str) -> Optional[np.ndarray]:
        """加载模板图,缺失时登记到 missing_pics"""
        img = _load_pic(path)
        if img is None:
            self.missing_pics.append(self.PIC_LABELS.get(name, name))
        return img

    def log(self, message: str):
        if self._log_callback is not None:
            try:
                self._log_callback(message)
            except Exception:
                pass

    @staticmethod
    def _sleep(seconds: float, should_continue=None):
        """分片睡眠,顺手检查停止标志,避免点了停止还要等满一个长延时"""
        end = time.time() + max(seconds, 0.0)
        while True:
            remain = end - time.time()
            if remain <= 0:
                return True
            if should_continue is not None and not should_continue():
                return False
            time.sleep(min(remain, 0.2))

    def capture(self, hwnd: int) -> Optional[PicCapture]:
        """后台截图,失败返回 None"""
        return self._cap.capture(hwnd)

    @staticmethod
    def _find_on_frame(frame: np.ndarray, template: Optional[np.ndarray],
                       threshold: float) -> Optional[tuple]:
        """在一帧画面上找单个模板,返回中心点(客户区坐标)"""
        if frame is None or template is None:
            return None
        result = match_templates_on_frame(frame, [template], thresholds=[threshold], to_gray=True)
        return result[0] if result else None

    # ------------------------------------------------------------------ 幽灵键鼠

    def prepare_driver(self):
        """
        把幽灵键鼠的拟人延时压到最低。

        驱动默认是"轨迹移动每步 4~8ms + 按下释放 30~100ms + 按键 30~100ms"，
        报名/确认/连点这类固定坐标操作不需要拟人轨迹，压到 10~20ms 能省一大半时间。
        """
        try:
            SetGhostMouse().set_mouse_movement_speed(10)
            SetGhostMouse().set_mouse_move_delay(1, 2)
            SetGhostMouse().set_mouse_click_delay(10, 20)
            SetGhostBoards().set_press_key_delay(10, 20)
        except Exception:
            # 驱动没加载(比如无界面自检)时不影响流程,后续动作会自己失败
            pass

    def restore_driver(self):
        """恢复驱动默认延时,避免影响用户手动操作手感"""
        try:
            SetGhostMouse().set_mouse_movement_speed(8)
            SetGhostMouse().set_mouse_move_delay(4, 8)
            SetGhostMouse().set_mouse_click_delay(30, 100)
            SetGhostBoards().set_press_key_delay(30, 100)
        except Exception:
            pass

    def click_client_point(self, hwnd: int, client_point: tuple) -> bool:
        """
        点客户区坐标: 换算成屏幕坐标后由幽灵鼠标点击
        activate_windows 在 mouse_click_pos 内部完成(硬件事件只到前台,必须先借前台)
        """
        if client_point is None:
            return False
        try:
            screen_point = coordinate_change_from_windows(hwnd, client_point)
            return self.common_options.mouse_click_pos(
                hwnd, screen_point, 0,
                before_delay=self.click_before_delay,
                after_delay=self.click_after_delay)
        except Exception:
            return False

    def click_template(self, hwnd: int, template: Optional[np.ndarray],
                       threshold: float = None) -> bool:
        """找图并点击,找不到返回 False"""
        if template is None:
            return False
        try:
            point = self._find.get_windows_image_rect(
                hwnd, template,
                threshold=self.THRESHOLD if threshold is None else threshold,
                coordinate_change_to_windows=False)
        except Exception:
            return False
        if point is None:
            return False
        return self.click_client_point(hwnd, point)

    def press_key(self, hwnd: int, key_str: str, hold: float = 0.05) -> bool:
        """
        用幽灵键盘按一下。
        硬件按键同样只送到前台窗口,所以按键前先把游戏窗口借到前台。

        失败必须能被看见：早期这里 activate 失败直接 return False、驱动拒绝按键也
        只是返回 False，而调用方不看返回值，就表现成"识别到了但一个键都没按出去、
        日志还一片正常"。现在统一走 _note_key_fail 打告警。
        """
        if not key_str:
            return False
        try:
            if not self._win.activate_windows(hwnd):
                self._note_key_fail(f"切前台失败，键 {key_str} 没有发出")
                return False
            if hold > 0.02:
                _ok = SetGhostBoards().click_press_and_release_by_key_name_hold_time(key_str, hold)
            else:
                _ok = SetGhostBoards().click_press_and_release_by_key_name(key_str)
        except Exception as exc:
            self._note_key_fail(f"按键异常 {key_str}: {exc}")
            return False
        if not _ok:
            self._note_key_fail(f"驱动拒绝按键 {key_str}（键名可能不在驱动支持列表里）")
            return False
        self._key_fail_count = 0
        return True

    def _note_key_fail(self, reason: str):
        """按键失败限流告警：前 3 次每次报，之后每 30 秒最多报一条"""
        self._key_fail_count += 1
        _now = time.time()
        if self._key_fail_count <= 3 or _now - self._last_key_warn > 30:
            self._last_key_warn = _now
            self.log(f"凌霄城：按键失败 —— {reason}（累计 {self._key_fail_count} 次）")

    # ------------------------------------------------------------------ 识别

    def probe_dialog(self, hwnd: int) -> dict:
        """
        一次截图同时判断: 武师对话框是否打开 + 十个门派徽记的位置/是否已挑战过 + 挑战点不足提示

        :return: {"ok": bool,              截图是否成功
                  "dialog": bool,          对话框是否在
                  "dialog_point": (x,y)|None,
                  "sects": [{"key","name","point","done"}],  按屏幕上从上到下排序
                  "no_points": (x,y)|None}
        """
        _cap = self.capture(hwnd)
        if _cap is None or getattr(_cap, "pic_content", None) is None:
            return {"ok": False, "dialog": False, "dialog_point": None, "sects": [], "no_points": None}
        frame = _cap.pic_content

        _keys = list(self.sect_pics.keys())
        _templates = [self.pic_dialog] + [self.sect_pics[_k] for _k in _keys] + [self.pic_no_points]
        _thresholds = ([self.THRESHOLD]
                       + [self.SECT_THRESHOLD] * len(_keys)
                       + [self.THRESHOLD])
        try:
            _results = match_templates_on_frame(frame, _templates, thresholds=_thresholds, to_gray=True)
        except Exception:
            return {"ok": False, "dialog": False, "dialog_point": None, "sects": [], "no_points": None}

        _dialog_point = _results[0]
        _no_points = _results[-1]
        _sects = []
        for _index, _key in enumerate(_keys):
            _point = _results[1 + _index]
            if _point is None:
                continue
            _sects.append({"key": _key,
                           "name": self.sect_names.get(_key, _key),
                           "point": _point,
                           "done": self.is_sect_done(frame, _point)})
        # 按纵坐标排序,和界面里的列表顺序一致
        _sects.sort(key=lambda item: (item["point"][1], item["point"][0]))
        return {"ok": True, "dialog": _dialog_point is not None, "dialog_point": _dialog_point,
                "sects": _sects, "no_points": _no_points}

    def is_sect_done(self, frame: np.ndarray, sect_point: tuple) -> bool:
        """
        判断某个门派徽记旁边有没有"已挑战过"标记。
        标记固定出现在徽记右侧同一行,所以在徽记右侧开一条横条 ROI 去找,比全屏找快得多。
        """
        if frame is None or self.pic_done is None or sect_point is None:
            return False
        try:
            height, width = frame.shape[:2]
            x0 = max(0, int(sect_point[0]) - 20)
            x1 = min(width, int(sect_point[0]) + self.DONE_DX)
            y0 = max(0, int(sect_point[1]) - self.DONE_DY)
            y1 = min(height, int(sect_point[1]) + self.DONE_DY)
            if x1 - x0 < 8 or y1 - y0 < 8:
                return False
            roi = frame[y0:y1, x0:x1]
            return self._find_on_frame(roi, self.pic_done, self.DONE_THRESHOLD) is not None
        except Exception:
            return False

    def probe_battle(self, hwnd: int) -> dict:
        """
        一次截图判断战斗态: 是否在战斗、目标血量档位、目标是否已死、是否胜利/结算、是否挑战点不足
        """
        _cap = self.capture(hwnd)
        if _cap is None or getattr(_cap, "pic_content", None) is None:
            return {"ok": False}
        frame = _cap.pic_content
        _templates = [self.pic_in_fight, self.pic_hp_full, self.pic_hp_low,
                      self.pic_boss_dead, self.pic_win, self.pic_settle, self.pic_no_points]
        try:
            _results = match_templates_on_frame(frame, _templates,
                                                thresholds=[self.THRESHOLD] * len(_templates),
                                                to_gray=True)
        except Exception:
            return {"ok": False}
        return {"ok": True,
                "in_fight": _results[0] is not None,
                "hp_full": _results[1] is not None,
                "hp_low": _results[2] is not None,
                "boss_dead": _results[3] is not None,
                "win": _results[4] is not None,
                "settle_done": _results[5] is not None,
                "no_points": _results[6] is not None}

    def wait_dialog(self, hwnd: int, timeout: float, should_continue=None,
                    poll_interval: float = 0.5) -> dict:
        """
        等武师对话框出现(用户手动跑到凌霄城点开对话,或者上一个势力结算后回到对话)
        """
        deadline = time.time() + max(timeout, 0.0)
        while time.time() < deadline:
            if should_continue is not None and not should_continue():
                break
            _probe = self.probe_dialog(hwnd)
            if _probe["ok"] and _probe["dialog"]:
                return _probe
            if not self._sleep(poll_interval, should_continue):
                break
        return {"ok": False, "dialog": False, "dialog_point": None, "sects": [], "no_points": None}

    # ------------------------------------------------------------------ 流程

    def run_one_sect(self, hwnd: int, sect_key: str, setting: dict,
                     should_continue=None, on_stage=None) -> str:
        """
        完整跑一个门派势力: 选徽记 -> 我要挑战 -> 技艺比拼 -> 逐关战斗 -> 结算领奖

        :param hwnd: 游戏窗口句柄
        :param sect_key: 门派键名(gb/jzt/...)
        :param setting: get_lingxiao_city_setting() 的返回值
        :param should_continue: 无参回调,返回 False 时尽快中断
        :param on_stage: 单参回调,用于把"第几关"之类的进度写给界面
        :return: "done" 完成 / "done_before" 本周已挑战过 / "no_points" 次数不足
                 / "timeout" 战斗超时 / "failed" 识别或点击失败 / "stopped" 用户停止
        """
        _name = self.sect_names.get(sect_key, sect_key)
        _step = float(setting.get("step_delay", 0.4))

        # 每个势力开始前重新扫一次：上一轮战斗可能改变了界面布局，不能沿用旧坐标
        _probe = self.probe_dialog(hwnd)
        if not _probe["ok"]:
            self.log(f"凌霄城：窗口截图失败，无法识别界面（窗口可能被最小化或完全遮挡）")
            return "failed"
        if not _probe["dialog"]:
            self.log(f"凌霄城：没有找到武师对话框，请先跑到凌霄城武师处并打开对话")
            return "failed"

        _target = next((item for item in _probe["sects"] if item["key"] == sect_key), None)
        if _target is None:
            self.log(f"凌霄城：对话框里没有找到【{_name}】的徽记（列表没滚到，或素材不匹配）")
            return "failed"
        if _target["done"]:
            self.log(f"凌霄城：【{_name}】本周已挑战过，跳过")
            return "done_before"
        if _probe.get("no_points") is not None:
            self.log(f"凌霄城：提示挑战点不足，本周次数已用完")
            return "no_points"

        # 1) 选势力
        self.log(f"凌霄城：【{_name}】开始挑战")
        if not self.click_client_point(hwnd, _target["point"]):
            return "failed"
        if not self._sleep(_step, should_continue):
            return "stopped"

        # 2) 我要挑战 -> 技艺比拼
        if not self.click_template(hwnd, self.pic_challenge):
            self.log(f"凌霄城：【{_name}】没找到“我要挑战”按钮")
            self._safe_quit(hwnd, _step)
            return "failed"
        if not self._sleep(_step, should_continue):
            return "stopped"
        if not self.click_template(hwnd, self.pic_compete):
            self.log(f"凌霄城：【{_name}】没找到“技艺比拼”按钮")
            self._safe_quit(hwnd, _step)
            return "failed"

        # 3) 等进场景(读条)，以"进入战斗"标记出现为准
        if not self._wait_spawn(hwnd, setting, should_continue):
            self.log(f"凌霄城：【{_name}】等待进入场景超时")
            self._safe_quit(hwnd, _step)
            return "timeout"

        # 4) 逐关战斗
        return self._fight(hwnd, _name, setting, should_continue, on_stage)

    def _wait_spawn(self, hwnd: int, setting: dict, should_continue=None) -> bool:
        """等读条结束: 出现"进入战斗"标记,或已经能识别到血条"""
        deadline = time.time() + self.SPAWN_TIMEOUT
        _poll = float(setting.get("poll_interval", 0.5))
        while time.time() < deadline:
            if should_continue is not None and not should_continue():
                return False
            _battle = self.probe_battle(hwnd)
            if _battle.get("ok") and (_battle.get("in_fight") or _battle.get("hp_full")
                                      or _battle.get("hp_low") or _battle.get("settle_done")):
                return True
            if not self._sleep(_poll, should_continue):
                return False
        return False

    def _fight(self, hwnd: int, sect_name: str, setting: dict,
               should_continue=None, on_stage=None) -> str:
        """
        战斗循环: 放技能 -> 判血条 -> 目标死了等下一关 -> 胜利/结算就收尾
        每关单独计时(fight_timeout)，击杀一只 BOSS 后重新计时。
        """
        _skills = list(setting.get("skill_keys") or ["1"])
        _skill_interval = float(setting.get("skill_interval", 0.6))
        _hold = float(setting.get("key_hold", 0.05))
        _poll = float(setting.get("poll_interval", 0.5))
        _tab_key = setting.get("tab_key") or ""
        _tab_every = max(1, int(setting.get("tab_every_rounds", 3)))
        _retreat_key = setting.get("retreat_key") or ""
        _timeout = float(setting.get("fight_timeout", 150.0))

        _stage = 0          # 当前第几关(BOSS 序号)，只用于日志
        _round = 0          # 技能轮次
        _press_fail = 0     # 连续按键失败次数
        _stage_deadline = time.time() + _timeout
        _last_dead_log = 0.0

        while True:
            if should_continue is not None and not should_continue():
                return "stopped"
            if time.time() > _stage_deadline:
                self.log(f"凌霄城：【{sect_name}】第 {_stage + 1} 关超过 {_timeout:.0f} 秒未结束，"
                         f"按超时退出（该势力按当前进度结算）")
                self._safe_quit(hwnd, float(setting.get("step_delay", 0.4)))
                return "timeout"

            _battle = self.probe_battle(hwnd)
            if not _battle.get("ok"):
                self.log(f"凌霄城：【{sect_name}】战斗中截图失败，退出该势力")
                return "failed"

            # 挑战点/次数不足，直接收工
            if _battle.get("no_points"):
                self.log(f"凌霄城：提示挑战点不足，停止挑战")
                return "no_points"

            # 结算：胜利或完成挑战界面
            if _battle.get("settle_done") or _battle.get("win"):
                self.log(f"凌霄城：【{sect_name}】战斗胜利，进入结算")
                return self._settle(hwnd, setting, should_continue)

            # 目标已死：这一关过了，等下一只 BOSS 刷新
            if _battle.get("boss_dead"):
                _stage += 1
                _round = 0
                _stage_deadline = time.time() + _timeout
                if on_stage is not None:
                    try:
                        on_stage(_stage)
                    except Exception:
                        pass
                if time.time() - _last_dead_log > 2.0:
                    _last_dead_log = time.time()
                    self.log(f"凌霄城：【{sect_name}】第 {_stage} 关目标已击杀，等待下一关")
                if not self._sleep(max(_poll, 0.6), should_continue):
                    return "stopped"
                continue

            # 目标低血且配置了撤退键(躲大招/解控)，先按一下再继续输出
            if _battle.get("hp_low") and _retreat_key:
                self.press_key(hwnd, _retreat_key, _hold)
                self._sleep(0.2, should_continue)

            # 放技能：按配置顺序循环，每 N 轮切一次目标
            if _skills:
                _key = _skills[_round % len(_skills)]
                if self.press_key(hwnd, _key, _hold):
                    _press_fail = 0
                else:
                    _press_fail += 1
                    if _press_fail >= self.KEY_FAIL_LIMIT:
                        self.log(f"凌霄城：【{sect_name}】连续 {_press_fail} 次技能键都没发出去，"
                                 f"停止该势力（不是打不过，是按键根本没生效）")
                        self.log("    逐项排查：①游戏窗口是否被其它窗口挡住/最小化（抢不到前台就发不出硬件按键）；"
                                 "②游戏里技能的实际按键是否就是 " + "/".join(_skills) +
                                 "（在游戏快捷键设置里核对）；③游戏是否开着输入法或聊天框导致按键被吃掉。")
                        self._safe_quit(hwnd, float(setting.get("step_delay", 0.4)))
                        return "failed"
                _round += 1
                if _tab_key and _round % _tab_every == 0:
                    self.press_key(hwnd, _tab_key, _hold)
            if not self._sleep(_skill_interval, should_continue):
                return "stopped"

    def _settle(self, hwnd: int, setting: dict, should_continue=None) -> str:
        """结算界面: 等动画 -> 领奖 -> 退出,然后回到对话框"""
        _settle_wait = float(setting.get("settle_wait", 8.0))
        _step = float(setting.get("step_delay", 0.4))
        # 结算面板通常要滚一段经验/奖励动画，先等一小会儿再点领奖
        if not self._sleep(min(_settle_wait, 3.0), should_continue):
            return "stopped"
        for _ in range(3):
            if not self._sleep(self.SETTLE_STABLE, should_continue):
                return "stopped"
            if self.click_template(hwnd, self.pic_claim, threshold=0.80):
                break
        self._safe_quit(hwnd, _step)
        return "done"

    def _safe_quit(self, hwnd: int, step: float):
        """异常路径下的兜底退出: 点“退出”把对话关掉,避免卡在半路"""
        try:
            if self.pic_quit is not None:
                self.click_template(hwnd, self.pic_quit)
                time.sleep(max(step, 0.2))
        except Exception:
            pass


def _attr_of(pic_name: str) -> str:
    """模板配置键名 -> 实例属性名（把 CORE_PICS 这类配置键映射成 pic_xxx）"""
    _map = {
        "dialog_anchor": "pic_dialog",
        "btn_challenge": "pic_challenge",
        "btn_compete": "pic_compete",
        "btn_quit": "pic_quit",
        "in_fight": "pic_in_fight",
        "hp_full": "pic_hp_full",
        "hp_low": "pic_hp_low",
        "boss_dead": "pic_boss_dead",
        "win": "pic_win",
        "settle_done": "pic_settle",
    }
    return _map.get(pic_name, f"pic_{pic_name}")
