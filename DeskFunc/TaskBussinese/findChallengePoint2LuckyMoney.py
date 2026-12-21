import time

import cv2
import numpy as np
from numpy import fromfile

from DeskFunc.TaskBussinese.commonOperations import CommonOperations
from Utils.FindWindowsImage import WindowsHandle, FindWindowsImageTemplate
from Utils.ImageUtils.MonitorDisplay import coordinate_change_from_windows
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse
from Utils.loadResources import GetConfig


def _load_pic(img_path: str) -> np.ndarray:
    """
    加载图片,文件不存在时返回None
    :param img_path:
    :return:
    """
    try:
        return cv2.imdecode(fromfile(img_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception:
        return None


class ChangePoint2LuckyMoney:
    """
    挑战点兑换幸运硬币

    提速说明：
    1、元素坐标缓存：识别成功一次后就记住元素在窗口内的坐标，后续轮次直接点，不再逐步截图查找；
    2、单帧多模板：校验时只截一次窗口画面，在同一帧上匹配多个模板，省掉重复截图和大图颜色转换；
    3、结果预览("可获得的幸运硬币")这一步默认跳过，可在 配置-兑换速度 里打开。
    """

    # 元素坐标缓存键名(坐标为窗口客户区内坐标,窗口移动也不受影响)
    KEY_SHOP_BOOK = "shop_book"
    KEY_BOOK_PAGE = "book_page"
    KEY_EXCHANGE_BUTTON = "exchange_button"
    KEY_BACKPACK_ITEM = "backpack_item"
    KEY_RECYCLE_BOX = "recycle_box"
    KEY_RESULT_PREVIEW = "result_preview"
    KEY_EXCHANGE_OK = "exchange_ok"
    KEY_EXCHANGE_RE_OK = "exchange_re_ok"

    # 判断"兑换界面还开着"的辅助信号。
    # 关键坑：pic_recycle_box 是"空回收栏"模板，物品一旦放进去就匹配不到了。
    # 原来只认它当界面锚点，回收确认框开着的时候会被误判成"窗口关了"。
    # 下面这些元素任意一个还在，都说明 NPC 对话框/兑换界面并没有关。
    EXCHANGE_UI_KEYS: tuple = (
        KEY_SHOP_BOOK, KEY_BOOK_PAGE, KEY_RECYCLE_BOX,
        KEY_EXCHANGE_OK, KEY_RESULT_PREVIEW,
    )

    # 一轮兑换的点击顺序
    CLICK_ORDER: tuple = (
        KEY_BOOK_PAGE,
        KEY_EXCHANGE_BUTTON,
        KEY_BACKPACK_ITEM,
        KEY_RECYCLE_BOX,
        KEY_RESULT_PREVIEW,
        KEY_EXCHANGE_OK,
        KEY_EXCHANGE_RE_OK,
    )

    # 复用坐标前,元素位置偏移超过该像素数就认为界面已变化,需要重新识别
    POS_TOLERANCE: int = 15

    # 有缓存坐标时,只在缓存位置周围这么大范围内搜索(像素)。
    # 整屏匹配一个模板约 30ms,缩到 400x400 只要 1~2ms,结果完全一致;
    # 万一元素真的挪了位置,ROI 内会找不到,调用方会自动退回整屏再搜一次(不会漏检)
    ROI_RADIUS: int = 200

    # 坐标键名 -> 对应的查找方法名(快速通道里缓存缺失时用来回退查找)
    FIND_METHOD_NAME: dict = {
        KEY_BOOK_PAGE: "find_change_point_book_page",
        KEY_EXCHANGE_BUTTON: "find_change_point_exchange_button",
        KEY_BACKPACK_ITEM: "find_backpack_item_pic",
        KEY_RECYCLE_BOX: "find_recycle_box",
        KEY_RESULT_PREVIEW: "find_recycle_box_result",
        KEY_EXCHANGE_OK: "find_exchange_ok",
        KEY_EXCHANGE_RE_OK: "find_exchange_re_ok",
    }

    def __init__(self):
        self.windows_opt = WindowsHandle()
        self.windows_find = FindWindowsImageTemplate()
        pic_template = GetConfig().get_change_2_lucky_money()  # 所有用得到的图标模板

        # 缺失的模板图片列表(素材未随项目发布时保证程序可正常启动)
        self.missing_pics: list = []

        def _try_load(path: str, name: str, required: bool = True):
            img = _load_pic(path)
            if img is None and required:
                self.missing_pics.append(name)
            return img

        self.pic_challenge_point_shop_book = _try_load(pic_template.challenge_point_shop_book, "夺魄勾心刺.png")  # 夺魄的列表
        self.pic_challenge_point_book_page = _try_load(pic_template.challenge_point_book_page, "武学书页.png")  # 技能书页
        self.pic_challenge_point_exchange_button = _try_load(pic_template.challenge_point_exchange_button, "兑换.png")  # 兑换书页的按钮
        self.pic_backpack_item_pic = _try_load(pic_template.backpack_item_pic, "背包中的书页.png")  # 背包中的夺魄书页
        self.pic_recycle_box = _try_load(pic_template.recycle_box, "回收物品存放栏.png")  # 兑换窗口
        # 结果预览"可获得的幸运硬币"，默认跳过该步骤，所以不作为必需素材
        self.pic_recycle_box_result = _try_load(pic_template.recycle_box_result, "可获得的幸运硬币.png", required=False)
        self.pic_exchange_ok = _try_load(pic_template.exchange_ok, "确定兑换幸运硬币.png")  # 兑换按钮
        self.pic_exchange_re_ok = _try_load(pic_template.exchange_re_ok, "兑换时的二次确认.png")  # 二次确认
        # 偶发"继续修炼"弹窗：会遮挡兑换界面，出现后必须先点掉。缺失时跳过该检测，不影响原有功能
        self.pic_continue_practice = _try_load(pic_template.continue_practice, "继续修炼.png", required=False)

        # 所有必需模板齐全才认为功能可用
        self.available: bool = not self.missing_pics

        # 点击延时(由任务线程按"兑换速度"配置写入)
        self.click_before_delay: float = 0.1
        self.click_after_delay: float = 0.3
        # 固定坐标连点时直接把鼠标定位到目标点，不再走拟人轨迹：
        # movemouseto 是多次相对移动拼出来的，几百像素要几十毫秒，一轮 6 次点击就是几百毫秒
        self.instant_move: bool = True

        # 元素坐标缓存：键名 -> (窗口客户区x, 客户区y)
        self.coords: dict = {}

        self.common_options = CommonOperations()  # 通用操作

    # ------------------------------------------------------------------ 基础操作

    def _click_client_point(self, hwnd: int, client_point: tuple, instant: bool = None) -> bool:
        """
        把窗口客户区坐标转换成屏幕坐标后点击
        :param hwnd:
        :param client_point: 窗口客户区坐标
        :param instant: 是否直接定位到目标点(固定坐标连点用，省掉拟人轨迹的开销)；
                        None 表示用配置里的 instant_move
        :return:
        """
        screen_point: tuple = coordinate_change_from_windows(hwnd, client_point)
        _instant: bool = self.instant_move if instant is None else instant
        return self.common_options.mouse_click_pos(hwnd, screen_point, 0,
                                                   before_delay=self.click_before_delay,
                                                   after_delay=self.click_after_delay,
                                                   instant_move=_instant)

    def _find_and_click(self, hwnd: int, template: np.ndarray, key: str,
                        default_when_missing: bool = False) -> bool:
        """
        查找模板 -> 记录坐标 -> 点击
        :param hwnd:
        :param template: 模板图
        :param key: 坐标缓存键名
        :param default_when_missing: 没找到时返回的值
        :return:
        """
        point: tuple = self.windows_find.get_windows_image_rect(hwnd, template, threshold=0.9,
                                                                coordinate_change_to_windows=False)
        if point is None:
            return default_when_missing
        self.coords[key] = point  # 记住位置,下一轮可复用
        return self._click_client_point(hwnd, point)

    # ------------------------------------------------------------------ 坐标缓存

    @classmethod
    def click_order(cls, skip_result_step: bool) -> tuple:
        """
        本轮需要点击的元素顺序
        :param skip_result_step: 是否跳过"可获得的幸运硬币"步骤
        """
        if skip_result_step:
            return tuple(key for key in cls.CLICK_ORDER if key != cls.KEY_RESULT_PREVIEW)
        return cls.CLICK_ORDER

    def coords_ready(self, skip_result_step: bool) -> bool:
        """
        坐标缓存是否已经齐全(齐全时才可以走"只点不找"的快速通道)
        """
        return all(self.coords.get(key) is not None for key in self.click_order(skip_result_step))

    def reset_coords(self):
        """
        清空坐标缓存，强制下一轮重新识别
        """
        self.coords.clear()

    @classmethod
    def exchange_ui_visible(cls, probe: dict) -> bool:
        """
        probe 里任意一个兑换界面元素还在，就认为界面没关。
        这是为了避免"空回收栏模板匹配不到"被当成关窗。
        """
        return any(probe.get(key) is not None for key in cls.EXCHANGE_UI_KEYS)

    @classmethod
    def pending_confirm_visible(cls, probe: dict) -> bool:
        """
        回收确认框还开着、等着点"确定"的状态。

        判定必须同时满足：
          1) 单"确定"按钮还在（说明回收对话框开着）；
          2) **空回收栏模板匹配不到**——物品已经放进回收槽，槽里不再是空的。

        实测空面板状态：单"确定"匹配度 0.9986、空回收栏 0.9861、
        "可获得的幸运硬币"匹配不到。如果只凭"确定"按钮就判成待确认，
        会在空面板状态一直空点"确定"，任务同样卡住。
        只有空回收槽消失而单"确定"还在，才是真的"物品已放入、等确认"。
        """
        return (probe.get("exchange_ok") is not None
                and probe.get("recycle_box") is None)

    def click_popup(self, hwnd: int, client_point: tuple) -> bool:
        """
        点掉已知坐标的弹窗（坐标由 probe_round 顺手拿到，不用再截一次图去查）
        """
        if client_point is None:
            return False
        return self._click_client_point(hwnd, client_point)

    def _roi_of(self, key: str) -> tuple:
        """
        用缓存坐标生成搜索区域(ROI)。没有缓存时返回 None(整屏搜索)

        :param key: 坐标缓存键名
        :return: (x1, y1, x2, y2) 或 None
        """
        _point: tuple = self.coords.get(key)
        if _point is None:
            return None
        _x, _y = int(_point[0]), int(_point[1])
        return (_x - self.ROI_RADIUS, _y - self.ROI_RADIUS,
                _x + self.ROI_RADIUS, _y + self.ROI_RADIUS)

    def probe_round(self, hwnd: int, tolerance: int = POS_TOLERANCE) -> dict:
        """
        每轮开始的一次性探测：**只截一次图**，同时判断
          1) 有没有"继续修炼"弹窗挡住界面（并把它的坐标带回来）；
          2) 两个锚点（技能书页、兑换窗口）是不是还在上一轮的位置；
          3) 回收确认框是不是还开着（单"确定"按钮 / "可获得的幸运硬币"）。

        第 3 点是这次卡死的关键：pic_recycle_box 是"空回收栏"模板，物品放进去后
        就匹配不到了。原来只靠它判断窗口在不在，会把"确定框还开着"误判成关窗。

        原来这是两次调用（_dismiss_continue_practice + verify_anchors），
        等于每轮多截一次图、多把整屏转一次灰度（约 46ms）。

        :return: {"capture_ok": bool,    截图是否成功
                  "popup": (x, y) | None, 弹窗坐标（客户区），没有则为 None
                  "anchors_ok": bool,     坐标是否可以复用（走"只点不找"快速通道）
                  "shop_book" / "book_page" / "recycle_box" /
                  "exchange_ok" / "result_preview": (x, y) | None}
        """
        _results: list = self.windows_find.match_multi_one_capture(
            hwnd,
            [self.pic_continue_practice, self.pic_challenge_point_shop_book,
             self.pic_challenge_point_book_page, self.pic_recycle_box,
             self.pic_exchange_ok, self.pic_recycle_box_result],
            # 弹窗判定略宽松，其他元素保持原来的 0.9
            threshold=[0.85, 0.9, 0.9, 0.9, 0.9, 0.9],
            # 有缓存坐标的元素只在附近搜；弹窗没有固定位置，始终整屏
            rois=[None, self._roi_of(self.KEY_SHOP_BOOK),
                  self._roi_of(self.KEY_BOOK_PAGE), self._roi_of(self.KEY_RECYCLE_BOX),
                  self._roi_of(self.KEY_EXCHANGE_OK), self._roi_of(self.KEY_RESULT_PREVIEW)],
        )
        if _results is None:
            return {"capture_ok": False, "popup": None, "anchors_ok": False,
                    "shop_book": None, "book_page": None, "recycle_box": None,
                    "exchange_ok": None, "result_preview": None}

        (_popup, _shop_book, _book_page, _recycle_box,
         _exchange_ok, _result_preview) = _results

        _cached_book = self.coords.get(self.KEY_BOOK_PAGE)
        _cached_recycle = self.coords.get(self.KEY_RECYCLE_BOX)
        _anchors_ok = False
        if None not in (_cached_book, _cached_recycle, _book_page, _recycle_box):
            if (abs(_book_page[0] - _cached_book[0]) <= tolerance
                    and abs(_book_page[1] - _cached_book[1]) <= tolerance
                    and abs(_recycle_box[0] - _cached_recycle[0]) <= tolerance
                    and abs(_recycle_box[1] - _cached_recycle[1]) <= tolerance):
                _anchors_ok = True

        # 对比完再刷新缓存（顺序不能反，否则等于拿自己跟自己比，永远"没变"）
        for _key, _point in ((self.KEY_SHOP_BOOK, _shop_book),
                             (self.KEY_BOOK_PAGE, _book_page),
                             (self.KEY_RECYCLE_BOX, _recycle_box),
                             (self.KEY_EXCHANGE_OK, _exchange_ok),
                             (self.KEY_RESULT_PREVIEW, _result_preview)):
            if _point is not None:
                self.coords[_key] = _point

        return {"capture_ok": True, "popup": _popup, "anchors_ok": _anchors_ok,
                "shop_book": _shop_book, "book_page": _book_page,
                "recycle_box": _recycle_box, "exchange_ok": _exchange_ok,
                "result_preview": _result_preview}

    def probe_after_exchange(self, hwnd: int) -> dict:
        """
        一轮点击之后的复核探测：**只截一次图**，判断兑换到底成没成。

        快速通道按缓存坐标连点，极速档位下（每步 0.04s）点击节奏可能快于界面响应：
        后面的点击会落空，甚至点到窗口的关闭按钮把兑换窗口点掉。
        所以"点完了"不等于"兑换成功"，必须再看一眼界面。

        注意：这里同时检测"继续修炼"弹窗。弹窗会盖住整个兑换界面，
        导致兑换窗口/书页全都匹配不到——不区分的话就会把"被弹窗挡住"
        误判成"兑换窗口已关闭"，任务直接收工。

        :return: {"capture_ok": bool,      截图是否成功
                  "popup": (x, y) | None,       "继续修炼"弹窗（挡住界面时优先点掉它）
                  "book_page": (x, y) | None,   技能书页
                  "recycle_box": (x, y) | None, 空回收栏（物品放进去后就会匹配不到）
                  "re_ok": (x, y) | None}       二次确认按钮（还在说明确认框没关掉，本轮没兑成）
                  "shop_book" / "exchange_ok" / "result_preview":
                      夺魄列表 / 回收框单"确定"按钮 / 可获得物品，均为界面存活信号
        """
        _results: list = self.windows_find.match_multi_one_capture(
            hwnd,
            [self.pic_challenge_point_book_page, self.pic_recycle_box,
             self.pic_exchange_re_ok, self.pic_continue_practice,
             self.pic_challenge_point_shop_book, self.pic_exchange_ok,
             self.pic_recycle_box_result],
            # 弹窗判定略宽松，与 probe_round 保持一致
            threshold=[0.9, 0.9, 0.9, 0.85, 0.9, 0.9, 0.9],
            # 有缓存坐标的元素只在附近搜；弹窗始终整屏
            rois=[self._roi_of(self.KEY_BOOK_PAGE), self._roi_of(self.KEY_RECYCLE_BOX),
                  self._roi_of(self.KEY_EXCHANGE_RE_OK), None,
                  self._roi_of(self.KEY_SHOP_BOOK), self._roi_of(self.KEY_EXCHANGE_OK),
                  self._roi_of(self.KEY_RESULT_PREVIEW)],
        )
        if _results is None:
            return {"capture_ok": False, "popup": None, "book_page": None,
                    "recycle_box": None, "re_ok": None, "shop_book": None,
                    "exchange_ok": None, "result_preview": None}

        (_book_page, _recycle_box, _re_ok, _popup,
         _shop_book, _exchange_ok, _result_preview) = _results

        # 顺手刷新锚点缓存，下一轮才能继续复用坐标
        for _key, _point in ((self.KEY_BOOK_PAGE, _book_page),
                             (self.KEY_RECYCLE_BOX, _recycle_box),
                             (self.KEY_EXCHANGE_RE_OK, _re_ok),
                             (self.KEY_SHOP_BOOK, _shop_book),
                             (self.KEY_EXCHANGE_OK, _exchange_ok),
                             (self.KEY_RESULT_PREVIEW, _result_preview)):
            if _point is not None:
                self.coords[_key] = _point

        return {"capture_ok": True, "popup": _popup, "book_page": _book_page,
                "recycle_box": _recycle_box, "re_ok": _re_ok,
                "shop_book": _shop_book, "exchange_ok": _exchange_ok,
                "result_preview": _result_preview}

    def verify_anchors(self, hwnd: int, tolerance: int = POS_TOLERANCE) -> bool:
        """
        复用坐标前的校验：只截一次画面，确认两个"锚点"元素(技能书页、兑换窗口)仍在上一轮识别到的位置。
        校验通过则顺手刷新缓存；位置偏移过大或元素消失说明界面变化，需要重新识别。
        :param hwnd:
        :param tolerance: 允许的位置偏差(像素)
        :return: 是否可以复用坐标
        """
        _cached_book_page = self.coords.get(self.KEY_BOOK_PAGE)
        _cached_recycle = self.coords.get(self.KEY_RECYCLE_BOX)
        if _cached_book_page is None or _cached_recycle is None:
            return False

        _results: list = self.windows_find.match_multi_one_capture(
            hwnd, [self.pic_challenge_point_book_page, self.pic_recycle_box], threshold=0.9)
        if _results is None:
            return False

        for _cached, _current in ((_cached_book_page, _results[0]), (_cached_recycle, _results[1])):
            if _current is None:
                return False
            if abs(_current[0] - _cached[0]) > tolerance or abs(_current[1] - _cached[1]) > tolerance:
                return False

        self.coords[self.KEY_BOOK_PAGE] = _results[0]
        self.coords[self.KEY_RECYCLE_BOX] = _results[1]
        return True

    def click_cached(self, hwnd: int, key: str) -> bool:
        """
        直接点击缓存里的坐标
        """
        _point: tuple = self.coords.get(key)
        if _point is None:
            return False
        return self._click_client_point(hwnd, _point)

    def click_or_find(self, hwnd: int, key: str) -> bool:
        """
        快速通道用：有缓存坐标就直接点，没有才回退去查找(并顺手补上缓存)
        """
        if self.coords.get(key) is not None:
            return self.click_cached(hwnd, key)
        return getattr(self, self.FIND_METHOD_NAME[key])(hwnd)

    def click_book_page_cached(self, hwnd: int) -> bool:
        """
        复用已识别的技能书页坐标直接点击,没有缓存时才重新查找
        """
        return self.click_cached(hwnd, self.KEY_BOOK_PAGE) or self.find_change_point_book_page(hwnd)

    def click_recycle_box_cached(self, hwnd: int) -> bool:
        """
        复用已识别的兑换窗口坐标直接点击,没有缓存时才重新查找
        """
        return self.click_cached(hwnd, self.KEY_RECYCLE_BOX) or self.find_recycle_box(hwnd)

    # ------------------------------------------------------------------ 元素查找

    def find_change_point_shop_book(self, hwnd: int) -> bool:
        """
        查找夺魄的列表点击了没有
        """
        return self._find_and_click(hwnd, self.pic_challenge_point_shop_book, self.KEY_SHOP_BOOK)

    def find_change_point_book_page(self, hwnd: int) -> bool:
        """
        查找技能书页
        """
        return self._find_and_click(hwnd, self.pic_challenge_point_book_page, self.KEY_BOOK_PAGE)

    def find_change_point_exchange_button(self, hwnd: int) -> bool:
        """
        查找技能书页的兑换按钮(找不到时不阻断流程,与原逻辑保持一致)
        """
        return self._find_and_click(hwnd, self.pic_challenge_point_exchange_button,
                                    self.KEY_EXCHANGE_BUTTON, default_when_missing=True)

    def find_backpack_item_pic(self, hwnd: int) -> bool:
        """
        查找背包中的夺魄书页
        """
        return self._find_and_click(hwnd, self.pic_backpack_item_pic, self.KEY_BACKPACK_ITEM)

    def find_recycle_box(self, hwnd: int) -> bool:
        """
        查找兑换窗口
        """
        return self._find_and_click(hwnd, self.pic_recycle_box, self.KEY_RECYCLE_BOX)

    def find_recycle_box_result(self, hwnd: int) -> bool:
        """
        查找兑换结果预览(可获得的幸运硬币)
        """
        return self._find_and_click(hwnd, self.pic_recycle_box_result, self.KEY_RESULT_PREVIEW)

    def find_exchange_ok(self, hwnd: int) -> bool:
        """
        查找确认兑换按钮
        """
        return self._find_and_click(hwnd, self.pic_exchange_ok, self.KEY_EXCHANGE_OK)

    def find_continue_practice(self, hwnd: int) -> bool:
        """
        检测并点击偶发的"继续修炼"弹窗。
        :return: True-检测到并点击了弹窗; False-没有弹窗或模板缺失
        """
        if self.pic_continue_practice is None:
            return False
        point = self.windows_find.get_windows_image_rect(
            hwnd, self.pic_continue_practice, threshold=0.85)
        if point is None:
            return False
        return self.common_options.mouse_click_pos(
            hwnd, point, 0,
            before_delay=self.click_before_delay,
            after_delay=self.click_after_delay)

    def find_exchange_re_ok(self, hwnd: int) -> bool:
        """
        查找二次确认按钮
        """
        return self._find_and_click(hwnd, self.pic_exchange_re_ok, self.KEY_EXCHANGE_RE_OK)

    def check_pic_template_exist(self, hwnd: int) -> int:
        """
        检查图片模板是否存在(只截一次画面,同一帧上匹配两个模板)

        与旧实现相比少截一次图、少做一次大图颜色转换,并且查到的坐标会被缓存下来复用。

        :param hwnd:
        :return: -1: 未找到技能书页
                 -2: 未找到兑换窗口
                 -3: 窗口截图失败(窗口被最小化或不可见)
                 0: 一切正常
        """
        _results: list = self.windows_find.match_multi_one_capture(
            hwnd, [self.pic_challenge_point_book_page, self.pic_recycle_box], threshold=0.9)
        if _results is None:
            return -3

        _book_page, _recycle_box = _results[0], _results[1]
        if _book_page is not None:
            self.coords[self.KEY_BOOK_PAGE] = _book_page
        if _recycle_box is not None:
            self.coords[self.KEY_RECYCLE_BOX] = _recycle_box

        if _book_page is None:
            return -1
        if _recycle_box is None:
            return -2
        return 0
