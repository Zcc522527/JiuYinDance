# -*- coding: utf-8 -*-
"""
Rust 视觉核心（jiuyin_vision.dll）的 ctypes 封装。

dll 由 `rust_core/` 工程编译产出（cargo build --release），放在本文件同目录。
加载失败、平台不支持或运行异常时，`available()` 返回 False，
调用方自动回退到原来的 OpenCV 实现，不影响功能。

约定：source / template 必须是单通道 uint8、C 连续的 2D numpy 数组。
"""
import ctypes
import os
import threading

import numpy as np

DLL_NAME = "jiuyin_vision.dll"


class JvTemplate(ctypes.Structure):
    _fields_ = [
        ("data", ctypes.c_void_p),
        ("w", ctypes.c_int32),
        ("h", ctypes.c_int32),
        ("threshold", ctypes.c_double),
        ("max_cnt", ctypes.c_int32),
        ("has_roi", ctypes.c_int32),
        ("roi", ctypes.c_int32 * 4),
    ]


_lock = threading.Lock()
_lib = None
_loaded = False


def _candidate_paths() -> list:
    env = os.environ.get("JIUYIN_VISION_DLL")
    here = os.path.dirname(os.path.abspath(__file__))
    paths = []
    if env:
        paths.append(env)
    paths.append(os.path.join(here, DLL_NAME))
    # 打包后 _internal 根目录兜底
    paths.append(os.path.join(os.path.dirname(os.path.dirname(here)), DLL_NAME))
    return paths


def _load():
    global _lib, _loaded
    if _loaded:
        return _lib
    with _lock:
        if _loaded:
            return _lib
        _loaded = True
        if os.name != "nt" or os.environ.get("JIUYIN_NO_RUST"):
            return None
        for path in _candidate_paths():
            if not os.path.isfile(path):
                continue
            try:
                lib = ctypes.CDLL(path)
                lib.jv_version.restype = ctypes.c_int32
                lib.jv_version.argtypes = []
                if lib.jv_version() != 1:
                    continue
                lib.jv_capability.restype = ctypes.c_int32
                lib.jv_capability.argtypes = []
                cap = int(lib.jv_capability())
                # 主内核需要 AVX-512 VNNI；没有该指令集的机器继续走 OpenCV，性能不退化
                if not (cap & 1) and os.environ.get("JIUYIN_VISION_FORCE") != "1":
                    continue
                lib.jv_match_many.restype = ctypes.c_int32
                lib.jv_match_many.argtypes = [
                    ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32,
                    ctypes.POINTER(JvTemplate), ctypes.c_int32,
                    ctypes.POINTER(ctypes.c_float), ctypes.c_int32,
                    ctypes.POINTER(ctypes.c_int32),
                ]
                _lib = lib
                break
            except Exception:
                continue
    return _lib


def available() -> bool:
    return _load() is not None


def match_many(source: np.ndarray, templates: list, thresholds: list,
               max_cnts: list, rois: list) -> list:
    """
    在一帧灰度图上并行匹配多个模板。

    :return: 每个模板一个列表，元素为 (left, top, score)（整帧坐标，score 从高到低）。
    :raises RuntimeError: dll 未加载 / 参数类型不支持 / 内部错误（调用方回退 OpenCV）
    """
    lib = _load()
    if lib is None:
        raise RuntimeError("jiuyin_vision.dll 未加载")
    src = np.ascontiguousarray(source)
    if src.dtype != np.uint8 or src.ndim != 2:
        raise RuntimeError("source 必须是单通道 uint8 的 2D 数组")
    sh, sw = src.shape
    n = len(templates)
    if n == 0:
        return []
    tpl_arrays = []
    structs = (JvTemplate * n)()
    for i, tpl in enumerate(templates):
        t = np.ascontiguousarray(tpl)
        if t.dtype != np.uint8 or t.ndim != 2:
            raise RuntimeError("template 必须是单通道 uint8 的 2D 数组")
        tpl_arrays.append(t)
        th, tw = t.shape
        item = structs[i]
        item.data = t.ctypes.data
        item.w = int(tw)
        item.h = int(th)
        item.threshold = float(thresholds[i])
        item.max_cnt = int(max_cnts[i])
        roi = rois[i] if rois is not None else None
        if roi is None:
            item.has_roi = 0
            item.roi = (ctypes.c_int32 * 4)(0, 0, 0, 0)
        else:
            x1, y1, x2, y2 = (int(v) for v in roi)
            item.has_roi = 1
            item.roi = (ctypes.c_int32 * 4)(x1, y1, x2, y2)

    stride = max(8, max(int(m) for m in max_cnts) if max_cnts else 8)
    while True:
        out = np.zeros((n, stride, 3), dtype=np.float32)
        counts = np.zeros(n, dtype=np.int32)
        rc = lib.jv_match_many(
            src.ctypes.data, int(sw), int(sh),
            structs, int(n),
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), int(stride),
            counts.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        )
        if rc != 0:
            raise RuntimeError(f"jv_match_many 返回错误码 {rc}")
        max_need = int(counts.max()) if n else 0
        if max_need > stride:
            # 命中数超过预留槽位（极少见）：按实际数量重跑一次（stride 足够后不会超）
            stride = max_need
            continue
        break

    results = []
    for i in range(n):
        cnt = int(counts[i])
        if cnt <= 0:
            results.append([])
            continue
        rows = out[i, :cnt]
        results.append([
            (int(round(float(row[0]))), int(round(float(row[1]))), float(row[2]))
            for row in rows
        ])
    return results
