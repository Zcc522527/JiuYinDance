import configparser
import os
import time
from operator import itemgetter

import cv2
import numpy as np
from numpy import fromfile

from Utils.FindWindowsImage import FindWindowsImageTemplate
from Utils.loadResources import GetConfig


def _to_gray(image: np.ndarray):
    """
    统一转成灰度图。支持单通道 / BGR / BGRA，其它通道数返回 None 交给上层跳过。
    """
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        return None
    if image.ndim == 2:
        return image
    _channel = image.shape[2]
    if _channel == 1:
        return image[:, :, 0]
    if _channel == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if _channel == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    return None


def _normalize_light(gray: np.ndarray) -> np.ndarray:
    """
    拉伸整体亮度范围，削弱昼夜切换带来的“整体偏暗/偏亮”。

    用 1%~99% 分位数而不是最大最小值，避免界面上的极亮图标或极暗像素把范围撑坏；
    拉伸是线性变换，不改变按键本身的形状和边缘。
    """
    if gray is None or gray.size == 0:
        return gray
    _low, _high = np.percentile(gray, (1, 99))
    if _high - _low < 1:
        return gray
    _normalized = (gray.astype(np.float32) - float(_low)) * (255.0 / float(_high - _low))
    return np.clip(_normalized, 0, 255).astype(np.uint8)


def _auto_canny(gray: np.ndarray) -> np.ndarray:
    """
    自适应阈值 Canny。

    阈值按图像中位数动态计算：夜间画面整体变暗时中位数同步下降，阈值跟着下降，
    同一按键在白天/夜里都能提出来相近的边缘结构。固定阈值 Canny(100,200) 在夜间
    会因为梯度整体变小而提不出边缘，这是"白天好好的、晚上就不按"的直接原因。
    """
    if gray is None or gray.size == 0:
        return gray
    _median = float(np.median(gray))
    _lower = int(max(10.0, 0.66 * _median))
    _upper = int(max(_lower + 10.0, min(255.0, 1.33 * _median)))
    return cv2.Canny(gray, _lower, _upper)


def _verify_gray(gray_source: np.ndarray, gray_template: np.ndarray,
                 center: tuple, threshold: float) -> bool:
    """
    在原始灰度图上复核一处命中。

    边缘匹配只看“结构像不像”，画面复杂时局部纹理也能凑出高分，于是把并不存在的
    按键当真按键，接着按了一个游戏里根本没有的键。真实按键无论昼夜都保留完整的
    灰度结构，亮度拉伸后与模板的相关性明显高于随机纹理，所以拿原始灰度图再判一次。

    :param gray_source: 截图灰度图（与命中坐标同一坐标系）
    :param gray_template: 亮度归一化后的灰度模板
    :param center: 命中区域的中心点 (x, y)
    :param threshold: 复核阈值
    :return: 通过返回 True；越界、纯色区域或分数不足返回 False
    """
    if gray_source is None or gray_template is None:
        return False
    _th, _tw = gray_template.shape[:2]
    _sh, _sw = gray_source.shape[:2]
    _left = int(round(center[0] - _tw / 2.0))
    _top = int(round(center[1] - _th / 2.0))
    if _left < 0 or _top < 0:
        return False
    if _left + _tw > _sw or _top + _th > _sh:
        return False
    _patch = gray_source[_top:_top + _th, _left:_left + _tw]
    # 纯色区域在 CCOEFF_NORMED 下没有意义，直接判为不通过
    if float(np.std(_patch)) < 1e-6:
        return False
    _score = cv2.matchTemplate(_normalize_light(_patch), gray_template,
                               cv2.TM_CCOEFF_NORMED)[0, 0]
    return float(_score) >= threshold


def _load_roi() -> tuple:
    """
    读取团练按钮的搜索区域 app_config.ini -> [performance] dance_roi

    两种写法（逗号分隔 4 个数）：
        540,397,1340,682      绝对像素（只对当前客户区尺寸有效）
        28%,40%,70%,68%       相对比例（客户区尺寸变了也照样对，推荐）
    按钮在画面里的相对位置不随分辨率变化（实测 0.6~1.5 倍缩放都是按比例缩放），
    所以比例写法能跟着分辨率走。留空表示整屏。
    """
    try:
        cfg = configparser.ConfigParser(interpolation=None)   # 值里有 % ，必须关掉插值
        if not os.path.exists("app_config.ini"):
            return None
        cfg.read("app_config.ini", encoding="utf-8")
        raw = cfg.get("performance", "dance_roi", fallback="").strip()
        if not raw:
            return None
        parts = [v.strip() for v in raw.replace("，", ",").split(",")]
        if len(parts) != 4:
            return None
        if all(v.endswith("%") for v in parts):
            vals = [float(v[:-1]) / 100.0 for v in parts]
            if any(v < 0 or v > 1 for v in vals):
                return None
            x1, y1, x2, y2 = vals
            if x2 <= x1 or y2 <= y1:
                return None
            return ("pct", x1, y1, x2, y2)
        x1, y1, x2, y2 = [int(v) for v in parts]
        if x2 <= x1 or y2 <= y1:
            return None
        return ("px", x1, y1, x2, y2)
    except Exception:
        return None


# 命中坐标统计文件：放用户目录，避免程序装在 Program Files 时没权限写
def _roi_stats_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "JiuYinDance")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        folder = os.getcwd()
    return os.path.join(folder, "dance_roi_stats.json")


# 最多保留多少个原始命中点（够算分布又不会把文件写大）
_MAX_POINTS = 600


class _RoiTracker:
    """
    记录真实识别到的按钮坐标范围，用于事后把搜索区域收窄到那条带子上。

    思路：图标只说明"找什么"，不说明"出现在哪"。程序每识别到一次按钮就把坐标记下来，
    攒够样本后给出的 x1,y1,x2,y2 就是按钮实际出现过的包络（带留白）。
    收窄后匹配开销按面积线性下降，且只要按钮都落在里面，识别结果完全不变。
    """

    def __init__(self, pad: int = 120, min_samples: int = 6):
        self.pad = pad
        self.min_samples = min_samples
        self.x1 = self.y1 = 10 ** 9
        self.x2 = self.y2 = -1
        self.hits = 0
        self.frames = 0
        # 原始命中点（左上角坐标），留着才能事后判断"包络是不是被个别离群点撑大的"
        self.pts: list = []
        # 上次识别成功时的客户区尺寸，用来判断"分辨率/窗口大小是否变了"
        self.size: tuple = None
        self._stats_path = _roi_stats_path()
        self._load()

    # ---------------- 持久化

    def _load(self):
        try:
            if not os.path.exists(self._stats_path):
                return
            import json
            with open(self._stats_path, encoding="utf-8") as f:
                data = json.load(f)
            self.x1 = int(data.get("x1", self.x1))
            self.y1 = int(data.get("y1", self.y1))
            self.x2 = int(data.get("x2", self.x2))
            self.y2 = int(data.get("y2", self.y2))
            self.hits = int(data.get("hits", 0))
            self.frames = int(data.get("frames", 0))
            pts = data.get("pts")
            if isinstance(pts, list):
                self.pts = [[int(p[0]), int(p[1])] for p in pts if isinstance(p, (list, tuple)) and len(p) == 2]
            w, h = data.get("w"), data.get("h")
            if w and h:
                self.size = (int(w), int(h))
        except Exception:
            pass

    def _save(self, force: bool = False):
        # 只有"真的识别到按钮"才会写，一次几 KB，直接落盘更保险
        try:
            import json
            payload = {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2,
                       "hits": self.hits, "frames": self.frames}
            if self.pts:
                payload["pts"] = self.pts[-_MAX_POINTS:]
            if self.size:
                payload["w"], payload["h"] = self.size
            with open(self._stats_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except Exception:
            pass

    # ---------------- 记录

    def add_frame(self, positions: list, size: tuple = None):
        """positions: 本帧所有命中按钮的左上角坐标（已换算成全屏客户区坐标）"""
        if not positions:
            return
        if size:
            self.size = (int(size[0]), int(size[1]))
        for x, y in positions:
            x, y = int(x), int(y)
            self.x1 = min(self.x1, x)
            self.y1 = min(self.y1, y)
            self.x2 = max(self.x2, x)
            self.y2 = max(self.y2, y)
            self.pts.append([x, y])
            self.hits += 1
        if len(self.pts) > _MAX_POINTS:
            self.pts = self.pts[-_MAX_POINTS:]
        self.frames += 1
        self._save()

    def suggestion(self) -> str:
        """给出建议的搜索区域；样本不足时返回空串。有客户区尺寸时优先给百分比（抗分辨率变化）"""
        return self.suggestion_report().get("text", "")

    # ---------------- 几何换算

    def _hit_box_to_rect(self, x1, y1, x2, y2) -> tuple:
        """命中点(图标左上角) -> 实际搜索矩形：左边留 pad，右边再加一个图标宽 + pad，并夹在画面内"""
        rx1 = max(0, int(x1) - self.pad)
        ry1 = max(0, int(y1) - self.pad)
        rx2 = int(x2) + 40 + self.pad      # 40 = 图标宽高
        ry2 = int(y2) + 40 + self.pad
        if self.size:
            rx2, ry2 = min(self.size[0], rx2), min(self.size[1], ry2)
        rx2, ry2 = max(rx2, rx1 + 40), max(ry2, ry1 + 40)
        return rx1, ry1, rx2, ry2

    def _rect_to_text(self, rect: tuple) -> str:
        if self.size and self.size[0] > 0 and self.size[1] > 0:
            w, h = self.size
            pct = [min(100, max(0, round(v / total * 100)))
                   for v, total in zip(rect, (w, h, w, h))]
            return "{0}%,{1}%,{2}%,{3}%".format(*pct)
        return "{0},{1},{2},{3}".format(*rect)

    def _rect_area_ratio(self, rect: tuple) -> float:
        if not (self.size and self.size[0] > 0 and self.size[1] > 0):
            return 0.0
        w, h = self.size
        return max(1, rect[2] - rect[0]) * max(1, rect[3] - rect[1]) / float(w * h)

    def _rows_hit_box(self):
        """
        按 y 把命中点聚成"行"（按键提示本来就是一排图标），丢掉零散的行。

        为什么不直接用最小/最大外包：一个误命中就能把区域撑大好几倍。
        实测团练的点全在一行(y=743)，而历史上混进来的误命中分别在 y=320 / y=841，
        按行过滤能把它们剔掉，同时保证"整行"里每一个点都被保留（不会漏真按钮）。
        """
        pts = self.pts
        total = len(pts)
        if total < max(self.min_samples * 3, 20):
            return None
        ys_sorted = sorted({p[1] for p in pts})
        groups, cur = [], [ys_sorted[0]]
        for y in ys_sorted[1:]:
            if y - cur[-1] <= 60:
                cur.append(y)
            else:
                groups.append(cur)
                cur = [y]
        groups.append(cur)

        keep: list = []
        for group in groups:
            lo, hi = group[0], group[-1]
            member = [p for p in pts if lo <= p[1] <= hi]
            if len(member) >= max(3, total * 0.10):
                keep.extend(member)
        if not keep:
            return None
        xs = [p[0] for p in keep]
        ys = [p[1] for p in keep]
        return (min(xs), min(ys), max(xs), max(ys)), len(keep) / float(total)

    def guard_rect(self, frame_size: tuple = None, pad_x: int = 200, pad_y: int = 40) -> tuple:
        """
        "按键条带"的外接矩形(px)，给静止帧跳过当观察窗口用。

        优先用按行过滤后的包络——原始 min/max 会被历史离群点撑大（实测混进过
        y=320 的点，框高直接翻 5 倍，什么画面变化都能算进来，跳过就失效了）。
        横向多留 pad_x：按键提示是沿这一行依次出现的，留宽一点才不会被
        没见过的长连招顶到框外。纵向只留 pad_y + 一个图标高。
        没有足够样本时返回 None，调用方退回整帧。
        """
        rect = None
        rows = self._rows_hit_box()
        if rows:
            hit_box, cov = rows
            if cov >= 0.90:
                rect = (int(hit_box[0]) - pad_x, int(hit_box[1]) - pad_y,
                        int(hit_box[2]) + pad_x + 40, int(hit_box[3]) + pad_y + 40)
        if rect is None:
            if not (self.x2 >= 0 and self.hits >= self.min_samples):
                return None
            rect = (self.x1 - pad_x, self.y1 - pad_y,
                    self.x2 + pad_x + 40, self.y2 + pad_y + 40)

        # 窗口尺寸变了（改分辨率/全屏）按键行会按比例缩放，条带必须跟着缩放：
        # 否则条带盯错了地方，永远"没变化"，反而把真提示跳掉。缩放比例离谱就退回整帧。
        if frame_size and self.size and self.size[0] > 0 and self.size[1] > 0:
            fw, fh = int(frame_size[0]), int(frame_size[1])
            if abs(fw - self.size[0]) > 4 or abs(fh - self.size[1]) > 4:
                sx = fw / float(self.size[0])
                sy = fh / float(self.size[1])
                if not (0.4 <= sx <= 2.2 and 0.4 <= sy <= 2.2):
                    return None
                rect = (rect[0] * sx, rect[1] * sy, rect[2] * sx, rect[3] * sy)
        return tuple(int(v) for v in rect)

    def suggestion_report(self) -> dict:
        """
        建议的搜索区域 + 可信度信息。

        text       可直接填进 dance_roi 的值
        kind       box=最小/最大外包，rows=按行过滤后，none=样本不足
        coverage   历史命中点落在该区域内的比例
        area_ratio 该区域占整帧的面积（匹配耗时基本与面积成正比，越小越快）
        """
        report = {"text": "", "kind": "none", "coverage": 0.0, "area_ratio": 0.0,
                  "hits": self.hits, "frames": self.frames}

        # 有原始点就只信原始点，避免被早期版本的"纯包络"数据污染
        if len(self.pts) >= self.min_samples:
            xs = [p[0] for p in self.pts]
            ys = [p[1] for p in self.pts]
            base = (min(xs), min(ys), max(xs), max(ys))
        elif self.x2 >= 0 and self.hits >= self.min_samples:
            base = (self.x1, self.y1, self.x2, self.y2)
        else:
            return report

        base_rect = self._hit_box_to_rect(*base)
        report.update(text=self._rect_to_text(base_rect), kind="box", coverage=1.0,
                      area_ratio=self._rect_area_ratio(base_rect))

        rows = self._rows_hit_box()
        if rows:
            hit_box, cov = rows
            rect = self._hit_box_to_rect(*hit_box)
            ratio = self._rect_area_ratio(rect)
            # 只有明显更小、且覆盖住绝大多数命中时才采用
            if cov >= 0.90 and ratio < report["area_ratio"] * 0.95:
                report.update(text=self._rect_to_text(rect), kind="rows",
                              coverage=round(cov, 3), area_ratio=ratio)

        report["area_ratio"] = round(report["area_ratio"], 3)
        report["coverage"] = round(float(report["coverage"]), 3)
        return report


class FindButton:
    """
    团练授业、
    绿色的上下左右
    """

    def __init__(self):
        self._find_pic = FindWindowsImageTemplate()
        _dance_grey = GetConfig().get_dance_grey_pic()
        _dance_green = GetConfig().get_dance_green_pic()  # 漠西风涛使用
        _dance_whz = GetConfig().get_dance_whz_pic()  # 挖宝、望辉州
        # 按钮
        self.grey_up_path: str = self.load_pic(_dance_grey.dance_Up)
        self.grey_down_path: str = self.load_pic(_dance_grey.dance_Down)
        self.grey_left_path: str = self.load_pic(_dance_grey.dance_Left)
        self.grey_right_path: str = self.load_pic(_dance_grey.dance_Right)
        self.grey_J_path: str = self.load_pic(_dance_grey.dance_J)
        self.grey_K_path: str = self.load_pic(_dance_grey.dance_K)
        # 按钮(绿色,漠西风涛)
        self.green_up_path: str = self.load_pic(_dance_green.dance_Up)
        self.green_down_path: str = self.load_pic(_dance_green.dance_Down)
        self.green_left_path: str = self.load_pic(_dance_green.dance_Left)
        self.green_right_path: str = self.load_pic(_dance_green.dance_Right)

        self.button_list_grey: list = [
            ("UP", self.grey_up_path),
            ("Down", self.grey_down_path),
            ("Left", self.grey_left_path),
            ("Right", self.grey_right_path),
            ("J", self.grey_J_path),
            ("K", self.grey_K_path)
        ]

        self.button_list_green: list = [
            ("UP", self.green_up_path),
            ("Down", self.green_down_path),
            ("Left", self.green_left_path),
            ("Right", self.green_right_path)
        ]

        # 搜索区域（None = 整屏）。只影响速度，不影响识别逻辑：
        # 按钮都落在该区域内时结果完全一致，顺序也按 x 保持不变。
        self.roi: tuple = _load_roi()
        self._crop_offset: tuple = (0, 0)
        # 灰度复核：边缘匹配命中后再用亮度归一化的灰度图判一次，压掉误识别。
        # 阈值故意取得比边缘阈值低很多，只筛掉"明显不像"的，不影响夜间识别。
        self.verify_threshold: float = 0.6
        self._grey_gray_norm: dict = {}
        # 自适应边缘阈值：边缘图是二值结构，匹配度天然比彩色灰度低一点，
        # 夜间兜底用 0.75，漏掉的靠灰度复核兜住精度。
        self.night_edge_threshold: float = 0.75
        # 连续这么多轮一个按键都没识别到，才启用夜间兜底（正常亮度下永不启用）
        self.night_retry_rounds: int = 2
        self._miss_streak: int = 0
        # 边缘模板预计算：每帧只算源图，6 个模板不用重复 Canny
        self._grey_edge: list = []
        for _btn_name, _btn_pic in self.button_list_grey:
            self._grey_edge.append(self._build_edge_template(_btn_pic))
            try:
                self._grey_gray_norm[_btn_name] = _normalize_light(_to_gray(_btn_pic))
            except Exception:
                pass
        # 命中坐标统计（只记录，不改变识别行为），用于事后收窄搜索区域
        self._roi_tracker = _RoiTracker()
        # 静止帧跳过：每窗口记住"按键条带"的缩略指纹 + 上一帧有没有找到按钮
        self._guard_state: dict = {}
        self._guard_tol: float = 0.5        # 缩略图平均灰度差超过它就算"画面变了"
        self._guard_ratio: float = 0.02     # 变化像素(灰度差>=18)占比超过它也算"画面变了"
        self._guard_max_skip: int = 8       # 连续跳过这么多轮就强制匹配一次（兜底）
        # 计数器（只用于日志汇报，不影响识别）
        self.stats_matched: int = 0
        self.stats_skipped: int = 0
        self.stats_rejected: int = 0

    # ---------------- 静止帧跳过

    def _guard_band(self, width: int, height: int) -> tuple:
        """只盯"按键真正出现的那条横带"，拿不到历史命中才退回整个画面"""
        try:
            rect = self._roi_tracker.guard_rect((width, height))
            if rect:
                x1 = max(0, int(rect[0]))
                y1 = max(0, int(rect[1]))
                x2 = min(width, int(rect[2]))
                y2 = min(height, int(rect[3]))
                if x2 - x1 >= 40 and y2 - y1 >= 40:
                    return x1, y1, x2, y2
        except Exception:
            pass
        return 0, 0, width, height

    def _skip_static_frame(self, hwnd: int, frame: np.ndarray) -> bool:
        """
        这一帧还要不要做模板匹配。

        按键提示出现/消失/切换时，那条横带一定会有明显变化；反过来，横带和上一帧
        几乎一模一样、且上一帧也没找到按钮，就没必要把 6 个模板再匹配一遍。
        团练/授业里绝大部分时间都是这种空档，跳过它们能把空闲 CPU 降一个量级。

        安全措施：
          * 上一帧找到过按钮 -> 一律照常匹配（防止"按错了键、提示还留着"被跳过）；
          * 连续跳过 _guard_max_skip 轮 -> 强制匹配一次；
          * 任何异常 -> 照常匹配。

        "有没有变化"看两个指标，任一个超标就认为变了（宁可多匹配，不可漏提示）：
          * 缩略图平均灰度差 > _guard_tol（整片慢慢变亮/变暗）；
          * 灰度差 >= 18 的像素占比 > _guard_ratio（局部突然冒出个小图标）。
        用占比而不是最大值，是因为屏幕上零星几个像素的抖动不该被当成"画面变了"，
        否则跳过永远触发不了、白忙一场；而 40x40 的按键图标缩到 1/4 后约占 5%，
        稳稳超过 2% 这条线。
        """
        if hwnd is None or frame is None:
            return False
        state = self._guard_state.get(hwnd)
        try:
            h, w = frame.shape[:2]
            x1, y1, x2, y2 = self._guard_band(w, h)
            band = frame[y1:y2, x1:x2, :3]
            small = cv2.resize(band, (max(1, (x2 - x1) // 4), max(1, (y2 - y1) // 4)),
                               interpolation=cv2.INTER_AREA)
            small = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        except Exception:
            self._guard_state.pop(hwnd, None)
            return False

        changed = True
        prev_hit = False
        skip_count = 0
        if state is not None and state.get("sig") is not None \
                and state["sig"].shape == small.shape:
            diff = cv2.absdiff(small, state["sig"])
            mean_diff = float(diff.mean())
            ratio = float(np.count_nonzero(diff >= 18)) / float(diff.size)
            changed = mean_diff > self._guard_tol or ratio > self._guard_ratio
            prev_hit = bool(state.get("hit"))
            if not changed and not prev_hit:
                skip_count = int(state.get("skip", 0)) + 1

        self._guard_state[hwnd] = {"sig": small, "hit": False, "skip": skip_count}
        if prev_hit or changed or skip_count > self._guard_max_skip:
            return False
        return True

    def _crop_roi(self, orign_pic: np.ndarray) -> np.ndarray:
        """按配置裁剪搜索区域（支持像素/百分比），未配置或越界时返回原图"""
        self._crop_offset = (0, 0)
        if self.roi is None or orign_pic is None:
            return orign_pic
        try:
            h, w = orign_pic.shape[:2]
            mode, a, b, c, d = self.roi
            if mode == "pct":
                x1, y1 = int(a * w), int(b * h)
                x2, y2 = int(c * w), int(d * h)
            else:
                x1, y1, x2, y2 = a, b, c, d
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 - x1 < 80 or y2 - y1 < 80:
                return orign_pic
            self._crop_offset = (x1, y1)
            return orign_pic[y1:y2, x1:x2]
        except Exception:
            return orign_pic

    def _verify_all_results(self, source_pic: np.ndarray, all_results: list) -> list:
        """
        对灰色按钮的命中做灰度复核，返回与 all_results 顺序一致的新列表。

        :param source_pic: 本帧参与匹配的图（已按 ROI 裁剪，坐标与命中点同一坐标系）
        :param all_results: match_multi_all_rect 的返回值
        :return: 复核后的结果列表，未通过的模板位置为 None
        """
        _gray_src = _to_gray(source_pic)
        if _gray_src is None:
            return all_results
        _verified: list = []
        for (_btn_name, _), _coords in zip(self.button_list_grey, all_results):
            _template = self._grey_gray_norm.get(_btn_name)
            if not _coords or _template is None:
                _verified.append(_coords)
                continue
            _kept = [_c for _c in _coords
                     if _verify_gray(_gray_src, _template, _c, self.verify_threshold)]
            self.stats_rejected += len(_coords) - len(_kept)
            _verified.append(_kept or None)
        # 模板数量与结果数量不一致时（理论上不会发生）保持原样，避免丢结果
        if len(_verified) != len(all_results):
            return all_results
        return _verified

    def _match_night(self, source_pic: np.ndarray) -> list:
        """
        夜间兜底：亮度归一化 + 自适应 Canny 再匹配一遍，返回与 button_list_grey 对齐的结果。

        只在前面的正常匹配一个都没找到时调用，正常亮度下不会走到这里。
        """
        _gray = _to_gray(source_pic)
        if _gray is None:
            return [None] * len(self._grey_edge)
        # 底层匹配入口固定按 BGR 三通道做前处理，这里补一下通道再让它转回灰度，
        # 省掉重复的 Canny（图像内容不变，结果一致）。
        _match_source = cv2.cvtColor(_auto_canny(_normalize_light(_gray)), cv2.COLOR_GRAY2BGR)
        _count = len(self._grey_edge)
        return self._find_pic.match_multi_all_rect(
            source_image=_match_source,
            templates=list(self._grey_edge),
            thresholds=[self.night_edge_threshold] * _count,
            max_cnts=[0] * _count,
            edges=[False] * _count,
            coordinate_change_to_windows=False,
        )

    def roi_suggestion(self) -> str:
        """基于真实命中统计给出的建议搜索区域（样本不足时为空串）"""
        return self._roi_tracker.suggestion()

    def roi_suggestion_report(self) -> dict:
        """建议搜索区域 + 覆盖度/面积占比等细节，用于日志里讲清楚"为什么是这块" """
        return self._roi_tracker.suggestion_report()

    def check_frame_size(self, width: int, height: int) -> str:
        """
        客户区尺寸变了就提示：模板是像素级的，尺寸一变就匹配不上了。
        只在上次识别成功时记过尺寸、且现在对不上时才提示。
        """
        prev = self._roi_tracker.size
        if prev and (abs(prev[0] - width) > 4 or abs(prev[1] - height) > 4):
            return (f"游戏窗口客户区尺寸变了（{prev[0]}x{prev[1]} → {width}x{height}），"
                    f"团练图标是按旧尺寸截的，可能识别不到；"
                    f"请用「工具 → 素材工具（截模板 / 测匹配）」按当前窗口重新截取一次图标")
        return ""

    def note_frame_size(self, width: int, height: int):
        """记住当前客户区尺寸（识别成功时由调用方更新）"""
        self._roi_tracker.size = (int(width), int(height))

    @staticmethod
    def load_pic(pic_path: str):
        """
        加载图片
        :param pic_path:
        :return:
        """
        return cv2.imdecode(fromfile(pic_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)

    @staticmethod
    def _build_edge_template(pic: np.ndarray):
        """把按钮模板转成"亮度归一化 + 自适应 Canny"的边缘图（补成三通道给底层入口用）"""
        if pic is None:
            return None
        try:
            _edge = _auto_canny(_normalize_light(_to_gray(pic)))
            return cv2.cvtColor(_edge, cv2.COLOR_GRAY2BGR)
        except Exception:
            return None

    def find_pic_grey(self, orign_pic: np.ndarray) -> list:
        """
        团练、授业
        :return:
        """
        return self.__find_button_sort(orign_pic, "grey")

    def find_pic_green(self, orign_pic: np.ndarray) -> list:
        """
        绿色的按钮(漠西风涛)
        :param orign_pic:
        :return:
        """
        return self.__find_button_sort(orign_pic, "green")

    def find_button(self, orign_pic: np.ndarray, hwnd: int = None):
        """
        查询团练授业
        :param orign_pic: 整帧画面
        :param hwnd: 窗口句柄。传了就会启用"静止帧跳过"（每个窗口各自记状态），
                     不传则和以前一样每帧都匹配（兼容旧调用）
        :return:
        """
        _bu_list: list = self.__find_button_sort(orign_pic, "grey", hwnd)
        return _bu_list

    def find_button_green(self, orign_pic: np.ndarray):
        """
        发现绿色的按钮
        :param orign_pic:
        :return:
        """
        # height, width = orign_pic.shape[:2]
        #
        # # 截取图像的一半（假设水平截取）
        # half_height = height // 2
        # half_image = orign_pic[half_height:height, 0:width]

        _bu_list: list = self.__find_button_sort(orign_pic, "green")
        return _bu_list

    def __find_button_sort(self, orign_pic: np.ndarray, dance_type: str,
                           hwnd: int = None) -> list:
        """
        查询并排序
        :param dance_type: grey or green
        :param hwnd: 窗口句柄，传了才启用静止帧跳过
        :return:
        """
        if dance_type == "grey":
            # 团练授业：自适应边缘 + 灰度复核，见下面的匹配段
            _btn_list: list = self.button_list_grey
        else:
            # 绿色的按钮，颜色差异大，直接灰度匹配
            _btn_list = self.button_list_green

        _search_button_list: list = []
        # 静止帧跳过：按键条带没变化、上轮也没找到按钮，这一帧直接返回空，省掉 28ms 的匹配
        if dance_type == "grey" and self._skip_static_frame(hwnd, orign_pic):
            self.stats_skipped += 1
            return []
        self.stats_matched += 1
        # 只搜配置好的区域（默认整屏，等价于原行为）。
        # 注意：dance_roi 是照着"团练/授业"学出来的，漠西风涛(green)的界面完全不同，
        # 套上去只会漏识别，所以绿色模式永远整屏搜索。
        _full_size = (orign_pic.shape[1], orign_pic.shape[0]) if orign_pic is not None else None
        if dance_type == "grey":
            orign_pic = self._crop_roi(orign_pic)
        else:
            self._crop_offset = (0, 0)
        # 一帧上并发匹配所有按钮：大图只做一次前处理，6 个模板并行匹配。
        # 正常路径保持原样（固定 Canny + 0.8），白天识别能力一个字都不动。
        _edge_mode: bool = (dance_type == "grey")
        _templates: list = [_btn_pic_tuple[1] for _btn_pic_tuple in _btn_list]
        _all_results: list = self._find_pic.match_multi_all_rect(
            source_image=orign_pic,
            templates=_templates,
            thresholds=[0.8] * len(_templates),
            max_cnts=[0] * len(_templates),
            edges=[_edge_mode] * len(_templates),
            coordinate_change_to_windows=False,
        )
        # 灰色（团练授业）再做一次灰度复核：边缘匹配只看结构，复杂画面里的局部纹理也能凑出高分。
        # 真正的按键被按错键的代价比漏一次大得多，所以宁可多判一道。
        # 绿色（漠西风涛）不在此列：它的图案本身颜色差异大，边缘特征才是主要依据。
        if _edge_mode:
            _all_results = self._verify_all_results(orign_pic, _all_results)
            if any(_all_results):
                self._miss_streak = 0
            else:
                # 夜间兜底：白天这些按键的匹配度在 0.95 以上；一旦画面整体变暗，
                # 固定阈值 Canny(100,200) 提不出边缘，整条按键栏会一个都匹配不到。
                # 所以只在"连续若干轮一个都没找到"时才换自适应阈值再找一遍：
                # 正常亮度下这条分支不会走，白天结果与改动前逐位一致。
                self._miss_streak += 1
                if self._miss_streak >= self.night_retry_rounds:
                    _night_results = self._verify_all_results(
                        orign_pic, self._match_night(orign_pic))
                    if any(_night_results):
                        _all_results = _night_results

        for (_btn_name, _), _button_list in zip(_btn_list, _all_results):
            if not _button_list:
                continue
            _button_list = sorted(_button_list)
            if [_btn_name, _button_list.copy()] not in _search_button_list:
                _search_button_list.append([_btn_name, _button_list.copy()])

        # 记录真实命中位置（换算回整屏坐标），供事后收窄搜索区域用；不参与识别判断。
        # 只统计灰色（团练授业）：绿色那套界面不同，混进来会把包络拉歪。
        if _search_button_list and dance_type == "grey":
            _ox, _oy = self._crop_offset
            _points = [(x + _ox, y + _oy)
                       for _coord_list in (item[1] for item in _search_button_list)
                       for x, y in _coord_list]
            try:
                self._roi_tracker.add_frame(_points, _full_size)
            except Exception:
                pass

        # 告诉"静止帧跳过"这一帧到底有没有按钮：有就一定要连续匹配，别把还留着的提示跳掉
        _state = self._guard_state.get(hwnd)
        if _state is not None:
            _state["hit"] = bool(_search_button_list)

        return self._optimized_sort(_search_button_list)

    @staticmethod
    def _optimized_sort(btn_list: list) -> list:
        """
        给按钮排序
        :param btn_list:
        :return:
        """
        flat_data = []
        for char, coord in btn_list:
            flat_data.extend((x, char) for x, _ in coord)
        return [char for _, char in sorted(flat_data, key=itemgetter(0))]


if __name__ == '__main__':
    # button_list: list = [["J", [(100, 30), (260, 30), (180, 30), (0, 30), (300, 30)]],
    #                      ["K", [(80, 30), (220, 30)]],
    #                      ["L", [(40, 30), (140, 30), (260, 30)]]
    #                      ]
    # # s = ["L", "K", "J", "L", "J", "K", "L"]
    # D = FindButton()
    # hw_id: int = 2557618
    # while 1:
    #     x = D.find_pic_grey(hw_id)
    #     if len(x) == 0:
    #         continue
    #     print(x)
    #     time.sleep(0.5)

    # def load_pic(pic_path):
    #     return cv2.imdecode(fromfile(pic_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    #
    # xxx = FindButton()
    # saa = FindWindowsImageTemplate().get_windows_image_all_rect(orign_image=load_pic(r"D:\2-5-0.png"),
    #                                                             read_image=load_pic(r'D:\SoftWare\Developed\Projected\JiuYinDnaceRemake\Resources\ImageTemplate\PicPointNum\点.png'),
    #                                                             threshold=0.9)
    # print(saa)
    pass
