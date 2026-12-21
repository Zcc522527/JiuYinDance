"""
自动喝酒(练酒量)：在背包里找到酒名文字 → 右键使用

流程与"御风神水"一致(开背包 → 找东西 → 右键)，区别是这里要反复喝、按节奏等下一碗：
  * 酒名文字模板来自 Resources/ImageTemplate/PicDrinkWine/ (二锅头/富春水/葡萄酒)
  * 缺哪一种就跳过哪一种；三种都缺时任务直接提示并结束，不会崩
  * 背包是否打开用现有的"物品"标签页模板判断(选背包页时点一下"物品"页)
"""
import os
import time

import cv2
import numpy as np
from numpy import fromfile

from Utils.FindWindowsImage import FindWindowsImageTemplate, WindowsHandle
from Utils.ImageUtils.MonitorDisplay import coordinate_change_from_windows
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostBoards, SetGhostMouse
from Utils.loadResources import DRINK_WINE_LIST, GetConfig

# 酒名是很小的文字块，阈值放太高会在字体抗锯齿上有波动，放太低又容易把别的字认成酒名
WINE_MATCH_THRESHOLD: float = 0.86
# 背包"物品"标签页模板(45x37)，和开包拾取用的是同一套(那边用的默认 0.7，这里稍严一点)
BAG_TAB_THRESHOLD: float = 0.75


class DrinkWineOperator:
    """自动喝酒的识别与操作封装"""

    def __init__(self, log_callback=None):
        self.windows_opt = WindowsHandle()
        self.windows_find = FindWindowsImageTemplate()
        self.boards = SetGhostBoards()
        self.mouse = SetGhostMouse()
        self.log = log_callback if log_callback is not None else (lambda msg: None)
        self._wine_paths: dict = {}
        self._wine_templates: dict = {}
        self._bag_clicked_img = None
        self._bag_clickable_img = None
        self._load_config()

    # ------------------------------------------------------------------ 配置与模板

    @staticmethod
    def _load_pic(path: str):
        """读模板图，文件缺失/损坏返回 None(不抛异常，交给上层提示缺素材)"""
        if not path or not os.path.isfile(path):
            return None
        try:
            image = cv2.imdecode(fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
            if image is None or image.size == 0:
                return None
            return image
        except Exception:
            return None

    def _load_config(self):
        try:
            config = GetConfig()
        except Exception as exc:  # noqa: BLE001
            self.log(f"读取配置失败: {exc}")
            return
        try:
            wine_pic = config.get_drink_wine_pic()
            for _name, _field in DRINK_WINE_LIST:
                _path = getattr(wine_pic, _field, "") or ""
                self._wine_paths[_name] = _path
                self._wine_templates[_name] = self._load_pic(_path)
        except Exception as exc:  # noqa: BLE001
            self.log(f"读取酒名模板配置失败: {exc}")
        try:
            bag_pic = config.get_backpack_item_pic()
            self._bag_clicked_img = self._load_pic(bag_pic.goods_bag_tag_clicked)
            self._bag_clickable_img = self._load_pic(bag_pic.goods_bag_tag_clickable)
        except Exception as exc:  # noqa: BLE001
            self.log(f"读取背包标签模板失败: {exc}")

    def reload(self):
        """重新读一遍配置与模板(改了设置后下一轮生效)"""
        self._wine_paths.clear()
        self._wine_templates.clear()
        self._load_config()

    def template_status(self) -> list:
        """
        每个酒种的素材状态，给设置界面和任务启动日志用
        :return: [(酒名, 是否就绪, 说明)]
        """
        out: list = []
        for _name, _field in DRINK_WINE_LIST:
            _path = self._wine_paths.get(_name, "")
            _img = self._wine_templates.get(_name)
            if _img is not None:
                out.append((_name, True, f"模板 {_img.shape[1]}x{_img.shape[0]}"))
            elif not _path:
                out.append((_name, False, "未在 FilePath.yaml 配置"))
            elif not os.path.isfile(_path):
                out.append((_name, False, f"缺少模板文件: {os.path.basename(_path)}"))
            else:
                out.append((_name, False, "模板文件读取失败"))
        return out

    def missing_wines(self, enabled_names: list) -> list:
        """启用了但还没有可用模板的酒种"""
        return [name for name in enabled_names if self._wine_templates.get(name) is None]

    def usable_wines(self, enabled_names: list) -> list:
        """启用了且有可用模板的酒种(按优先级顺序)"""
        return [(name, self._wine_templates[name]) for name in enabled_names
                if self._wine_templates.get(name) is not None]

    # ------------------------------------------------------------------ 识别

    def find_wine(self, hwnd: int, enabled_names: list):
        """
        截一帧背包画面，在启用的酒种里找酒名
        :return: (酒名, 客户区图片坐标(x, y)) 或 None
        """
        usable = self.usable_wines(enabled_names)
        if not usable:
            return None
        names = [name for name, _ in usable]
        templates = [img for _, img in usable]
        results = self.windows_find.match_multi_one_capture(
            hwnd, templates, threshold=WINE_MATCH_THRESHOLD, to_gray=False)
        if results is None:
            return None
        for name, point in zip(names, results):
            if point is not None:
                return name, point
        return None

    def bag_tab_state(self, hwnd: int):
        """
        看背包"物品"标签页现在是什么状态
        :return: ("clicked"|"clickable"|"", 客户区图片坐标或 None)
                 "" 表示没看到背包(背包没开或没识别到标签页)
        """
        templates = [self._bag_clicked_img, self._bag_clickable_img]
        if templates[0] is None and templates[1] is None:
            return "", None
        results = self.windows_find.match_multi_one_capture(
            hwnd, templates, threshold=BAG_TAB_THRESHOLD, to_gray=True)
        if results is None:
            return "", None
        if results[0] is not None:
            return "clicked", results[0]
        if results[1] is not None:
            return "clickable", results[1]
        return "", None

    # ------------------------------------------------------------------ 操作

    def activate(self, hwnd: int) -> bool:
        """激活游戏窗口，保证按键能被游戏收到"""
        try:
            return self.windows_opt.activate_windows(hwnd)
        except Exception:
            return False

    def press_key(self, key_name: str) -> bool:
        """按一下键(幽灵驱动)"""
        if not key_name:
            return False
        try:
            return bool(self.boards.click_press_and_release_by_key_name(str(key_name)))
        except Exception as exc:  # noqa: BLE001
            self.log(f"按键失败: {key_name} ({exc})")
            return False

    def _click_client(self, hwnd: int, client_point: tuple, right: bool = False) -> bool:
        """按客户区图片坐标点击(内部转屏幕坐标)"""
        try:
            screen_x, screen_y = coordinate_change_from_windows(
                hwnd, (int(client_point[0]), int(client_point[1])))
            self.mouse.move_mouse_to(int(screen_x), int(screen_y))
            if right:
                return bool(self.mouse.click_mouse_right_button())
            return bool(self.mouse.click_mouse_left_button())
        except Exception as exc:  # noqa: BLE001
            self.log(f"点击失败: {exc}")
            return False

    def open_bag(self, hwnd: int, bag_key: str, open_wait: float) -> bool:
        """
        确保背包打开且停在"物品"页
        :return: 确认背包已打开返回 True
        """
        state, pos = self.bag_tab_state(hwnd)
        if state == "clicked":
            return True
        if state == "clickable" and pos is not None:
            # 背包已经开着，只是停在别的页(材料/任务…) → 点一下"物品"页
            self._click_client(hwnd, pos, right=False)
            time.sleep(0.25)
            return self.bag_tab_state(hwnd)[0] == "clicked"
        # 背包没开：激活窗口后按开包键
        self.activate(hwnd)
        self.press_key(bag_key)
        if open_wait > 0:
            time.sleep(open_wait)
        state, pos = self.bag_tab_state(hwnd)
        if state == "clicked":
            return True
        if state == "clickable" and pos is not None:
            self._click_client(hwnd, pos, right=False)
            time.sleep(0.25)
            return self.bag_tab_state(hwnd)[0] == "clicked"
        return False

    def close_bag(self, hwnd: int, bag_key: str, open_wait: float = 0.3):
        """任务结束时如果背包还开着就关掉(背包本来就关着就不动)"""
        try:
            state, _ = self.bag_tab_state(hwnd)
            if state == "":
                return
            self.activate(hwnd)
            self.press_key(bag_key)
            if open_wait > 0:
                time.sleep(open_wait)
        except Exception:
            pass

    def use_wine(self, hwnd: int, client_point: tuple,
                 before_delay: float = 0.08, after_delay: float = 0.25) -> bool:
        """鼠标移到酒上 → 等一小会 → 右键喝掉 → 等一小会"""
        try:
            screen_x, screen_y = coordinate_change_from_windows(
                hwnd, (int(client_point[0]), int(client_point[1])))
            self.mouse.move_mouse_to(int(screen_x), int(screen_y))
            if before_delay > 0:
                time.sleep(before_delay)
            ok = bool(self.mouse.click_mouse_right_button())
            if after_delay > 0:
                time.sleep(after_delay)
            return ok
        except Exception as exc:  # noqa: BLE001
            self.log(f"右键喝酒失败: {exc}")
            return False
