"""
模板匹配
颜色匹配
图片掩码
"""
__version__ = '0.2.1'

import os
import threading
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from numpy import ndarray

# Rust 视觉核心（灰度 NCC 模板匹配）。加载失败时自动回退 OpenCV。
try:
    from . import RustVision as _RUST_VISION
except Exception:
    try:
        from Utils.ImageUtils import RustVision as _RUST_VISION
    except Exception:
        _RUST_VISION = None


# Rust 路径启用策略（2026-12-21 用真实截图 + PicLuckyMoney/PicDance 模板标定）：
#   * Rust 内核 AVX-512 VNNI 路径按 64 字节对齐模板行，单窗口实际算力 ≈
#     eff = ceil(tpl_w/64)*64 * tpl_h（不是 raw 像素数）；OpenCV 对大模板走 FFT，
#     模板一大反而是 cv2 快（400x400 ROI 下 260x134 模板：cv2 3.10ms vs Rust 22.79ms；
#     整帧 1904x1001 下 92x117：cv2 41.5ms vs Rust 155.6ms，260x134：43.2 vs 428.0）。
#   * eff <= 3584 且 搜索像素*eff >= 2e7 时 Rust 更快（整帧 48x48 eff=3072 快 1.25x、
#     83x26 eff=3328 快 1.21x、60x50 eff=3200 快 1.5x、126x28 eff=3584 快 1.11x）。
#   * eff > 3584 互有胜负或明显更慢：26x144(eff=9216) Rust 慢 1.8x、32x113(eff=7232) 慢 1.6x、
#     48x84(eff=5376) 慢 1.3x、60x60(eff=3840) 约持平（28.5 vs 28.3ms）、64x64(eff=4096) 慢 1.3x。
#   * 64 宽模板（tw == 64）在 AVX-512 路径实测每行耗时偏高约 1.7 倍：64x48(eff=3072) 慢 1.14x、
#     64x60(eff=3840) 慢 1.33x；eff <= 2048 的 64x20/64x28 仍快，故只排除 (tw==64 and eff>2048)。
#   * 工作量 < 2e7 时两者都不到 0.3ms，交 cv2 省调用开销（80x80 搜 60x60：cv2 0.246ms vs Rust 0.292ms）。
#   * 纯 ROI 多模板批量（`_try_rust_roi_match`，省掉整帧灰度化）实测 sumwork <= ~1e9 时 Rust 更快：
#     300x300 ROI 1~6 个小模板 Rust 2.4~6.7ms vs cv2 4.9~7.4ms；400x400 ROI 3 个模板起 cv2 反超
#     （sumwork 1.2e9：Rust 7.0ms vs cv2 6.9ms）；故纯 ROI 批量设 1e9 上限。
#   * 整帧 / 混合 ROI 的整批 `match_many` 按模板依次算，cv2 侧由线程池并行：只有单个模板时才划算
#     （整帧 1 个 60x60：Rust 29.9ms vs cv2 32.1ms；3 个小模板：Rust 73.7ms vs cv2 46.7ms），
#     多模板一律交 cv2 池。旧门控只按"搜索面积 <= 1.5M"判断，导致"400x400 ROI + 大模板"掉进
#     Rust 且与 OpenCV 线程争抢，生产形状慢 22%（36.7ms vs 44.7ms）；混合 ROI 里的大模板交 Rust
#     更会慢一个量级（实测 1076ms vs 41ms）。
_RUST_ALWAYS = os.environ.get("JIUYIN_RUST_ALWAYS") == "1"
_RUST_MAX_EFF_PIXELS = 3584
_RUST_MIN_WORK = 20_000_000
_RUST_ROI_BATCH_WORK = 1_000_000_000


def _rust_effective_pixels(tpl_w: int, tpl_h: int) -> int:
    """Rust AVX-512 路径的单窗口有效算力：模板行按 64 对齐后的宽 × 高"""
    tw = max(1, int(tpl_w))
    th = max(1, int(tpl_h))
    return ((tw + 63) // 64) * 64 * th


def _rust_worth(search_pixels: int, tpl_w: int, tpl_h: int) -> bool:
    """按有效向量算力（主因子）、64 宽形状例外与最小工作量判断这个模板交 Rust 是否划算"""
    tw = max(1, int(tpl_w))
    eff = _rust_effective_pixels(tw, tpl_h)
    if eff > _RUST_MAX_EFF_PIXELS:
        return False
    if tw == 64 and eff > 2048:
        return False
    return int(search_pixels) * eff >= _RUST_MIN_WORK


def _roi_bounds(roi, sw: int, sh: int):
    """把 ROI 夹到画面内，返回 (x1, y1, x2, y2)；ROI 缺失或非法返回 None"""
    if roi is None:
        return None
    try:
        x1, y1, x2, y2 = (int(v) for v in roi)
    except (TypeError, ValueError):
        return None
    x1 = max(0, min(x1, sw - 1))
    y1 = max(0, min(y1, sh - 1))
    x2 = max(x1 + 1, min(x2, sw))
    y2 = max(y1 + 1, min(y2, sh))
    return x1, y1, x2, y2


def _template_search_area(roi, tw: int, th: int, sw: int, sh: int) -> int:
    """单个模板的实际搜索面积：无 ROI / ROI 非法 / ROI 装不下模板都按整图算（与匹配逻辑一致）"""
    bounds = _roi_bounds(roi, sw, sh)
    if bounds is None:
        return sw * sh
    x1, y1, x2, y2 = bounds
    if x2 - x1 < tw or y2 - y1 < th:
        return sw * sh
    return (x2 - x1) * (y2 - y1)


def _rust_batch_worth(rois, templates, sw: int, sh: int) -> bool:
    """整批交 Rust 是否划算：Rust 的 match_many 按模板依次算，cv2 侧由线程池并行，
    因此整帧 / 混合 ROI 只有单个模板时才交 Rust 整批；纯 ROI 多模板走 `_try_rust_roi_match`"""
    active = [(i, tpl) for i, tpl in enumerate(templates) if tpl is not None]
    if len(active) != 1:
        return False
    i, tpl = active[0]
    th, tw = tpl.shape[:2]
    roi = rois[i] if rois is not None else None
    return _rust_worth(_template_search_area(roi, tw, th, sw, sh), tw, th)


def _try_rust_roi_match(im_source, templates, thresholds, max_cnts, rois, to_gray):
    """
    ROI 场景专属快速通道（Rust 核心 + 局部灰度化）。

    每个模板都带合法 ROI 时，只需要 ROI 范围内的灰度像素；
    不再对整帧做 BGR2RGB + 灰度（原来 1904x1001 全图转换要耗 4ms 左右），
    只转换各 ROI 区域并贴到一张同尺寸的灰度图里交给 Rust 匹配，坐标语义与全图路径完全一致。
    真机三种截图方式（BitBlt / PrintWindow / 屏幕区域）产出的都是 4 通道 BGRA，
    这里必须一并接受，否则该快速通道在真机上永远进不来（只剩 cv2 路径）。
    条件不满足（灰度入参 / 无 ROI / 模板尺寸不合法等）返回 None，由调用方走原路径。
    """
    if (_RUST_VISION is None or not _RUST_VISION.available() or not to_gray
            or not isinstance(im_source, np.ndarray)
            or im_source.dtype != np.uint8 or im_source.ndim != 3
            or im_source.shape[2] not in (3, 4)):
        return None
    src = np.asarray(im_source)
    sh, sw = src.shape[:2]
    _bgr_to_rgb = cv2.COLOR_BGRA2RGB if src.shape[2] == 4 else cv2.COLOR_BGR2RGB
    tpl_list: list = []
    idx_list: list = []
    regions: list = []
    work_total = 0
    for i, tpl in enumerate(templates):
        if tpl is None:
            continue
        roi = rois[i]
        if roi is None:
            return None
        bounds = _roi_bounds(roi, sw, sh)
        if bounds is None:
            return None
        x1, y1, x2, y2 = bounds
        t = _to_gray(tpl)
        if t.ndim != 2 or t.dtype != np.uint8:
            return None
        if x2 - x1 < t.shape[1] or y2 - y1 < t.shape[0]:
            return None
        if not _RUST_ALWAYS and not _rust_worth((x2 - x1) * (y2 - y1), t.shape[1], t.shape[0]):
            return None
        work_total += (x2 - x1) * (y2 - y1) * _rust_effective_pixels(t.shape[1], t.shape[0])
        idx_list.append(i)
        tpl_list.append(np.ascontiguousarray(t))
        regions.append((x1, y1, x2, y2))
    if not idx_list:
        return None
    if not _RUST_ALWAYS and work_total > _RUST_ROI_BATCH_WORK:
        return None
    try:
        gray = np.zeros((sh, sw), dtype=np.uint8)
        for (x1, y1, x2, y2) in regions:
            # 与原前处理严格一致：BGR/BGRA→RGB（丢弃 alpha）→ 再按 BGR2GRAY 权重转灰度
            patch = cv2.cvtColor(src[y1:y2, x1:x2], _bgr_to_rgb)
            gray[y1:y2, x1:x2] = _to_gray(patch)
        raw = _RUST_VISION.match_many(
            gray, tpl_list,
            [thresholds[i] for i in idx_list],
            [max_cnts[i] for i in idx_list],
            [rois[i] for i in idx_list],
        )
        results: list = [[] for _ in range(len(templates))]
        for pos, i in enumerate(idx_list):
            h, w = tpl_list[pos].shape
            results[i] = _to_result_dicts(raw[pos], w, h)
        return results
    except Exception:
        return None


def _to_result_dicts(raw_hits: list, w: int, h: int) -> list:
    """把 Rust 返回的 (left, top, score) 转成与 OpenCV 路径完全相同的字典结构"""
    return [dict(
        result=(left + w / 2, top + h / 2),
        rectangle=((left, top), (left, top + h), (left + w, top), (left + w, top + h)),
        confidence=score,
    ) for (left, top, score) in raw_hits]

# 多模板并行匹配的线程池(进程内共享，懒创建)。
# cv2.matchTemplate 只读源图、各自写自己的结果矩阵，因此并发执行的结果与串行逐位一致。
_MATCH_POOL: ThreadPoolExecutor = None
_MATCH_POOL_LOCK = threading.Lock()
# 小于这个像素数的源图不值得开线程(线程调度开销大于匹配本身)
_PARALLEL_MIN_PIXELS = 200_000


def _lower_current_thread_priority():
    """
    把当前线程降到"低于正常"优先级(每个线程只设一次)。

    识别是后台任务：它晚几十毫秒没人察觉，但和游戏抢 CPU 会直接掉帧。
    降优先级后系统始终先满足游戏和前台操作，匹配只在空闲 CPU 上跑。
    """
    if getattr(_PRIORITY_FLAG, "done", False):
        return
    _PRIORITY_FLAG.done = True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        # 句柄是 64 位，不声明 restype 会被截成 32 位，导致设置失败
        kernel32.GetCurrentThread.restype = wintypes.HANDLE
        kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
        kernel32.SetThreadPriority.restype = wintypes.BOOL
        THREAD_PRIORITY_BELOW_NORMAL = -1
        kernel32.SetThreadPriority(kernel32.GetCurrentThread(), THREAD_PRIORITY_BELOW_NORMAL)
    except Exception:
        pass


_PRIORITY_FLAG = threading.local()


def _get_match_pool() -> ThreadPoolExecutor:
    global _MATCH_POOL
    if _MATCH_POOL is None:
        with _MATCH_POOL_LOCK:
            if _MATCH_POOL is None:
                workers = max(2, min(6, (os.cpu_count() or 4) // 2))
                _MATCH_POOL = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="tpl-match")
    return _MATCH_POOL


def find_all_template(im_source: ndarray, im_template: ndarray,
                      threshold: float = 0.5,
                      max_cnt: int = 0,
                      auto_scale: tuple[float, float, float] = None,
                      edge: bool = False,
                      to_gray: bool = False):
    """
    在im_source中查找im_template的匹配位置，返回指定数量的匹配结果

    Args:
        im_source(string): 源图(大图)，opencv格式的图片
        im_template(string): 需要查找的图片(小图)，opencv格式的图片
        threshold: 阈值，当匹配度小于该阈值的时候，就忽略掉，是一个-1~1之间的值，通常小于0.5，匹配度就相当低了
        max_cnt: 最大匹配数量, 缺省为0, 即不限
        auto_scale: 是否自动缩放im_template来查找匹配，如果为None表示不缩放，如果需要缩放，那么传一个tuple：(min_scale, max_scale, step)，
        其中min_scale和max_scale分别是缩放倍数的下限和上限，都是小数，min_scale介于0~1之间，max_scale大于1, step表示从min尝试到max之间的步长,
        默认为0.1
        to_gray: 是否启用灰度模式
        step是从min_scale开始，逐步尝试到max_scale之间的步长，缺省值为0.1，例如(0.8, 1.6, 0.2)
        edge: 是否做边缘提取后再匹配，缺省为False，如果设置为True，会把源图和模板图，都基于Canny算法提取边缘，然后再做匹配
    Returns:
        匹配结果列表，每个结果包含以下属性：
        result: 匹配区域的中心点
        rectangle: 匹配区域的四角坐标
        confidence: 匹配程度, 是一个-1~1之间的值, 约大表示匹配度越高
    Raises:
        IOError: 读取文件失败
    """
    w, h = im_template.shape[1], im_template.shape[0]
    sw, sh = im_source.shape[1], im_source.shape[0]
    if w > sw or h > sh:
        raise RuntimeError(f"源图片尺寸({sw}x{sh})小于模板图片尺寸({w}x{h})，请检查！")
    """
    OpenCV 默认使用 BGR 顺序：读取图片时采用 Blue-Green-Red 的通道排列
    多数显示系统使用 RGB 顺序：如 matplotlib、网页显示等使用 Red-Green-Blue 排列
    从 BGR 格式转换为 RGB 格式，这样可以确保：
     - 图片颜色显示正确
     - 与大多数显示系统的颜色顺序保持一致
     - 避免颜色失真问题
    """
    # np.asarray 对 ndarray 不做拷贝，cvtColor 也不会改动入参，省掉每次 6MB 级别的整帧复制
    im_source = cv2.cvtColor(np.asarray(im_source), cv2.COLOR_BGR2RGB)
    if to_gray:
        # 如果启用了灰度渲染模式，可以加快匹配速度
        im_template = _to_gray(im_template)
        im_source = _to_gray(im_source)

    # 如果不使用灰度模式，需要处理多通道图像
    if not to_gray:
        # 检查是否为多通道图像，如果是则转换为3通道BGR
        if len(im_source.shape) == 3 and im_source.shape[2] == 4:
            im_source = cv2.cvtColor(im_source, cv2.COLOR_BGRA2BGR)
        if len(im_template.shape) == 3 and im_template.shape[2] == 4:
            im_template = cv2.cvtColor(im_template, cv2.COLOR_BGRA2BGR)

    if edge:
        # 如果启用边缘计算模式
        im_template = im_template.astype(np.uint8)
        im_source = im_source.astype(np.uint8)
        im_template = cv2.Canny(im_template, 100, 200)
        im_source = cv2.Canny(im_source, 100, 200)

    result = _internal_find(im_source, im_template, max_cnt, threshold)
    if len(result) == 0 and auto_scale is not None:
        # 如果匹配结果为0，并且缩放设置不为None
        scale_min: float = auto_scale[0]  # 最小缩放值
        scale_max: float = auto_scale[1]  # 最大缩放值
        step: float = auto_scale[2] if len(auto_scale) > 2 else 0.1  # 缩放步长
        for scale in np.arange(scale_min, scale_max, step):
            resized = cv2.resize(im_template, (int(w * float(scale)), int(h * float(scale))),
                                 interpolation=cv2.INTER_CUBIC)
            result = _internal_find(im_source, resized, max_cnt, threshold)
            if len(result) > 0:
                # 当结果不为0时，结束匹配
                break
    return result


def match_templates_on_frame(im_source: ndarray,
                             templates: list,
                             thresholds: list = None,
                             to_gray: bool = True,
                             rois: list = None) -> list:
    """
    在同一帧画面上依次匹配多个模板。
    与多次调用find_all_template的区别：源图只做一次颜色/灰度处理，模板预处理结果也一致，
    因此匹配结果与单个匹配完全相同，但省掉了重复的大图转换开销。

    Args:
        im_source: 源图(大图)，一帧画面可被多个模板共用
        templates: 模板图列表，元素为None时对应结果为None
        thresholds: 每个模板对应的阈值列表，长度需与templates一致，缺省0.9
        to_gray: 是否启用灰度模式(更快)
        rois: 每个模板的搜索区域 [(x1,y1,x2,y2) 或 None]，None 表示整图。
              只是缩小搜索面积，结果与整图匹配完全一致（目标在区域内时）
    Returns:
        列表，长度与templates一致，元素为匹配区域的中心点(x, y)，未匹配到为None
    """
    if not templates:
        return []
    if thresholds is None:
        thresholds = [0.9] * len(templates)
    if len(thresholds) != len(templates):
        raise ValueError("thresholds的长度必须与templates一致")

    # max_cnt=1：只要匹配度最高的那一个点
    raw_results = match_multi_on_frame(im_source, templates,
                                       thresholds=thresholds,
                                       max_cnts=[1] * len(templates),
                                       edges=[False] * len(templates),
                                       to_gray=to_gray,
                                       rois=rois)
    return [result[0]["result"] if result else None for result in raw_results]


def match_multi_on_frame(im_source: ndarray,
                         templates: list,
                         thresholds: list = None,
                         max_cnts: list = None,
                         edges: list = None,
                         to_gray: bool = True,
                         rois: list = None) -> list:
    """
    一次前处理 + 多模板并发匹配。每个模板可以有自己的阈值、最大匹配数、是否边缘匹配。

    与逐个调用 find_all_template 相比：
      * 大图的颜色/灰度/边缘提取只做一次（原来是每个模板各做一次）；
      * 多个模板的 matchTemplate 互不依赖，放到线程池里并发执行（cv2 会释放 GIL）。
    每个模板的匹配算法、输入图、阈值都与 find_all_template 完全相同，因此结果逐位一致，
    只是把串行等待换成了并行计算。

    Args:
        im_source: 源图(大图)，一帧画面可被多个模板共用
        templates: 模板图列表，元素为None时对应结果为[]
        thresholds: 每个模板的阈值，缺省0.9
        max_cnts: 每个模板的最大匹配数量，0 表示不限，缺省0
        edges: 每个模板是否做 Canny 边缘提取后再匹配，缺省False
        to_gray: 是否启用灰度模式(更快)
        rois: 每个模板的搜索区域 [(x1,y1,x2,y2) 或 None]，None 表示整图。
              ROI 只是把 matchTemplate 的搜索范围裁小，坐标会加回偏移，
              所以只要目标在 ROI 内，结果与整图匹配逐位一致
    Returns:
        列表，长度与templates一致；元素为 find_all_template 风格的匹配结果列表，未命中为[]
    """
    count = len(templates)
    if count == 0:
        return []
    if thresholds is None:
        thresholds = [0.9] * count
    if max_cnts is None:
        max_cnts = [0] * count
    if edges is None:
        edges = [False] * count
    if rois is None:
        rois = [None] * count
    for _name, _seq in (("thresholds", thresholds), ("max_cnts", max_cnts),
                        ("edges", edges), ("rois", rois)):
        if len(_seq) != count:
            raise ValueError(f"{_name}的长度必须与templates一致")

    # ROI 场景快速通道：只对 ROI 局部做灰度化 + Rust 匹配
    if not any(edges):
        _roi_result = _try_rust_roi_match(im_source, templates, thresholds,
                                          max_cnts, rois, to_gray)
        if _roi_result is not None:
            return _roi_result

    # 与 find_all_template 完全一致的前处理，保证匹配结果不变
    base = cv2.cvtColor(np.asarray(im_source), cv2.COLOR_BGR2RGB)
    if not to_gray and base.ndim == 3 and base.shape[2] == 4:
        base = cv2.cvtColor(base, cv2.COLOR_BGRA2BGR)
    if to_gray:
        base = _to_gray(base)

    # Rust 核心：灰度 + 无 Canny 边缘的常规匹配整批交给 jiuyin_vision.dll
    # （模板级 + 行块级 rayon 并行 + AVX-512 VNNI 内积；结果与 OpenCV 路径保持同一套坐标/NMS 语义）
    # 是否划算按搜索面积 × 模板像素的盈亏模型判断，不划算整批走 OpenCV（FFT）
    if (_RUST_VISION is not None and not any(edges)
            and base.ndim == 2 and base.dtype == np.uint8
            and _RUST_VISION.available()
            and (_RUST_ALWAYS or _rust_batch_worth(rois, templates, base.shape[1], base.shape[0]))):
        try:
            _idx_list: list = []
            _tpl_list: list = []
            _ok: bool = True
            for _i, _tpl in enumerate(templates):
                if _tpl is None:
                    continue
                _t = _to_gray(_tpl) if to_gray else _tpl
                if _t.ndim != 2 or _t.dtype != np.uint8:
                    _ok = False
                    break
                if _t.shape[0] > base.shape[0] or _t.shape[1] > base.shape[1]:
                    _ok = False
                    break
                _idx_list.append(_i)
                _tpl_list.append(np.ascontiguousarray(_t))
            if _ok:
                _raw = _RUST_VISION.match_many(
                    base, _tpl_list,
                    [thresholds[i] for i in _idx_list],
                    [max_cnts[i] for i in _idx_list],
                    [rois[i] for i in _idx_list],
                )
                _results: list = [[] for _ in range(count)]
                for _pos, _i in enumerate(_idx_list):
                    _h, _w = _tpl_list[_pos].shape
                    _results[_i] = _to_result_dicts(_raw[_pos], _w, _h)
                return _results
        except Exception:
            # 任何异常都回退到下面的 OpenCV 实现，保证功能不受影响
            pass

    edge_source = None
    if any(edges):
        # 边缘图对所有需要边缘匹配的模板是同一张，只算一次
        edge_source = cv2.Canny(base.astype(np.uint8), 100, 200)

    prepared: list = []
    for index, template in enumerate(templates):
        if template is None:
            continue
        use_edge = bool(edges[index])
        tpl = _to_gray(template) if to_gray else template
        if not to_gray and tpl.ndim == 3 and tpl.shape[2] == 4:
            tpl = cv2.cvtColor(tpl, cv2.COLOR_BGRA2BGR)
        if use_edge:
            tpl = cv2.Canny(tpl.astype(np.uint8), 100, 200)
        source = edge_source if use_edge else base
        offset = (0, 0)
        if rois[index] is not None:
            crop, offset = _crop_roi(source, rois[index], tpl.shape[1], tpl.shape[0])
            if crop is not None:
                source = crop
        prepared.append((index, source, tpl, max_cnts[index], thresholds[index], offset))

    results: list = [[] for _ in range(count)]
    if len(prepared) <= 1 or base.size < _PARALLEL_MIN_PIXELS:
        for index, source, tpl, max_cnt, threshold, offset in prepared:
            results[index] = _shift_results(_internal_find(source, tpl, max_cnt, threshold), offset)
        return results

    # 并发池里的每个模板都明确走 OpenCV（FFT 内部已多线程）：再叠加 Rust 的 rayon 线程池
    # 会和 OpenCV 线程互相争抢，实测生产形状反而慢 3%~6%。整批划算时上面已经整批交 Rust 了。
    pool = _get_match_pool()
    futures = [(index, offset, pool.submit(_internal_find, source, tpl, max_cnt, threshold, False))
               for index, source, tpl, max_cnt, threshold, offset in prepared]
    for index, offset, future in futures:
        results[index] = _shift_results(future.result(), offset)
    return results


def _crop_roi(source, roi, template_w: int, template_h: int):
    """
    按 ROI 裁剪搜索区域。

    :return: (裁剪后的图, 偏移量)；ROI 非法或装不下模板时返回 (None, (0, 0))，
             调用方会退回整图搜索，保证不漏检
    """
    bounds = _roi_bounds(roi, source.shape[1], source.shape[0])
    if bounds is None:
        return None, (0, 0)
    x1, y1, x2, y2 = bounds
    if x2 - x1 < template_w or y2 - y1 < template_h:
        return None, (0, 0)
    # 列切片在 numpy 里不连续，matchTemplate 读非连续内存会慢，先拷一份（300x300 不到 0.1ms）
    return np.ascontiguousarray(source[y1:y2, x1:x2]), (x1, y1)


def _shift_results(items: list, offset: tuple) -> list:
    """
    把 ROI 内匹配到的坐标换算回整帧坐标
    """
    if not items:
        return items
    dx, dy = offset
    if dx == 0 and dy == 0:
        return items
    for item in items:
        item["result"] = (item["result"][0] + dx, item["result"][1] + dy)
        item["rectangle"] = tuple((p[0] + dx, p[1] + dy) for p in item["rectangle"])
    return items


def _to_gray(image):
    """
    对图片进行灰度处理，用于加快匹配
    但是精度会降低
    """
    channel = 1 if len(image.shape) == 2 else image.shape[2]
    if channel == 1:
        # 如果图片本身就是灰度图片
        image_gray = image
    elif channel == 3:
        # 如果图片是彩色图片
        image_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif channel == 4:
        # 如果图片是带alpha通道的图片
        image_gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    else:
        raise RuntimeError(f"查询的图片通道数({channel})不支持进行灰度处理")
    return image_gray

def _ensure_valid_dtype(image):
    """
    确保图像数据类型符合OpenCV要求
    """
    if image.dtype != np.uint8 and image.dtype != np.float32:
        # 转换为uint8类型（最常用）
        if image.max() <= 1.0:
            # 如果像素值在0-1范围内，先乘以255
            image = (image * 255).astype(np.uint8)
        else:
            image = image.astype(np.uint8)
    return image


def _internal_find(gray_source, gray_template, max_cnt, threshold, use_rust: bool = True):
    """
    模板匹配
    # OpenCV 模板匹配方法比较

    根据提供的代码，其中使用了 `cv2.TM_CCOEFF_NORMED` 进行模板匹配，以下是三种主要方法的适用场景分析：

    ## `cv2.TM_CCOEFF_NORMED`（标准化相关系数匹配）

    - **最佳匹配值**：1（越大越好）
    - **适用场景**：
      - 图像内容相似但光照条件不同的情况
      - 需要对亮度变化具有鲁棒性的匹配
      - UI元素识别、图标匹配等场景
      - 代码中使用的默认方法，适用于大多数常规模板匹配任务

    ## `cv2.TM_SQDIFF`（平方差匹配）

    - **最佳匹配值**：0（越小越好）
    - **适用场景**：
      - 完全相同的图像匹配（理想条件下）
      - 对光照变化敏感的精确匹配
      - 背景单一且对比度高的图像匹配
      - 需要检测完全相同区域的应用

    ## `cv2.TM_CCORR_NORMED`（标准化相关匹配）

    - **最佳匹配值**：1（越大越好）
    - **适用场景**：
      - 图像亮度一致的理想匹配
      - 简单的模式识别任务
      - 对光照变化敏感的匹配需求
      - 与 `TM_CCOEFF_NORMED` 类似但对光照变化不如其鲁棒

    ## 在当前项目中的选择

    代码中选择 `cv2.TM_CCOEFF_NORMED` 是合理的，因为：

    1. **游戏自动化场景**：游戏界面可能存在轻微的光照变化
    2. **UI元素识别**：需要对亮度变化有一定容忍度
    3. **多平台兼容**：不同设备显示可能有亮度差异
    """
    # 确保输入图像类型正确
    _lower_current_thread_priority()
    gray_source = _ensure_valid_dtype(gray_source)
    gray_template = _ensure_valid_dtype(gray_template)

    # Rust 核心快速路径：单通道 uint8 直接交给 jiuyin_vision.dll，否则回退 OpenCV
    if use_rust and _RUST_VISION is not None and _RUST_VISION.available():
        try:
            _src = np.ascontiguousarray(gray_source)
            _tpl = np.ascontiguousarray(gray_template)
            if (_src.dtype == np.uint8 and _src.ndim == 2
                    and _tpl.dtype == np.uint8 and _tpl.ndim == 2
                    and _tpl.shape[0] <= _src.shape[0] and _tpl.shape[1] <= _src.shape[1]
                    and (_RUST_ALWAYS or _rust_worth(_src.size, _tpl.shape[1], _tpl.shape[0]))):
                _raw = _RUST_VISION.match_many(
                    _src, [_tpl], [threshold], [max_cnt], [None])[0]
                return _to_result_dicts(_raw, _tpl.shape[1], _tpl.shape[0])
        except Exception:
            pass

    w, h = gray_template.shape[1], gray_template.shape[0]
    sw, sh = gray_source.shape[1], gray_source.shape[0]
    res = cv2.matchTemplate(gray_source, gray_template, cv2.TM_CCOEFF_NORMED)
    result = []
    while True:
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
        top_left = max_loc
        if max_val < threshold:
            break

        left = top_left[0]
        top = top_left[1]
        middle_point = (left + w / 2, top + h / 2)
        result.append(dict(
            result=middle_point,
            rectangle=(top_left, (left, top + h), (left + w, top), (left + w, top + h)),
            confidence=max_val
        ))
        if max_cnt and len(result) >= max_cnt:
            break
        # 用最小值填充当前结果的周边区域，避免下次找到重叠的结果
        x1 = left - w + 1 if left - w + 1 > 0 else 0
        x2 = left + w - 1 if left + w - 1 < sw else sw
        y1 = top - h + 1 if top - h + 1 > 0 else 0
        y2 = top + h - 1 if top + h - 1 < sh else sh
        res[y1:y2, x1:x2] = -1000
    return result
