# -*- coding: utf-8 -*-
"""
把「pc助手1.9.0」的加密模板素材（DMDM）从我方屏幕/截图里还原成标准 PNG。

原理
----
原作者的 765 张模板是「大漠加密图片」，密码 8023，必须由大漠自己的解密逻辑
才能读出像素（我方的 cv2/PIL 读不了；大漠的 ImageToBmp 是收费功能，返回 0）。
但大漠的 FindPic 是免费功能，它认得这些图。于是：

    把截图铺到屏幕 -> 大漠 FindPic 找到模板落点 -> 大漠 Capture 截取该矩形

拿到的就是该模板在当前分辨率下的真实像素，比解密原素材更贴合本机。

环境要求
--------
* **32 位 Python**（原项目的 baidu.dll 是 32 位）。本仓库用
  `<工作区>\\_py32\\python.exe`（python-3.10.11-embed-win32）。
* 原项目目录里的 `data\\baidu.dll`（18 MB，带 SetPicPwd 的版本）。

用法
----
列出素材清单（名称 + 尺寸）::

    python Tools/pic_locate_extract.py list --set "D:\\...\\pc助手1.9.0\\data\\data7"

直接在当前屏幕上抓（先把游戏停在目标界面，不要遮挡）::

    python Tools/pic_locate_extract.py screen --set "...\\data7" --out Resources/ImageTemplate/PicLingXiao --keyword 凌霄

用已有截图抓（可多张，自动逐张尝试）::

    python Tools/pic_locate_extract.py shot --set "...\\data10" --shot a.png --shot b.png ^
        --out Resources/ImageTemplate/PicLingXiao --all

说明
----
* `--set` 决定用哪套模板当定位器。data7 / data10 对应作者两种界面比例；
  与你当前分辨率不一致时 FindPic 会全部 miss，日志会明确提示。
* 命中即落 PNG（24 位），未命中的模板会列出来，便于补截图。
* 分辨率/DPI：工具会先 SetProcessDPIAware，避免坐标被系统缩放。
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import struct
import sys
import time
import zlib

DEFAULT_PWD = "8023"

DEFAULT_DLL_CANDIDATES = (
    r"C:\Users\erce\Documents\Downloads\pc助手1.9.0\data\baidu.dll",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "Resources", "ImageTemplate", "FIleDll", "baidu.dll"),
)

DEFAULT_SET_CANDIDATES = (
    r"C:\Users\erce\Documents\Downloads\pc助手1.9.0\data\data7",
    r"C:\Users\erce\Documents\Downloads\pc助手1.9.0\data\data10",
)

# ---------------------------------------------------------------- 大漠 调用
# 偏移量来自对 PC助手 1.9.0 的反编译（baidu.cs 中 Marshal.GetDelegateForFunctionPointer）
_OFF = {
    "create": 109504,
    "release": 109600,
    "set_pic_pwd": 128304,
    "set_path": 125248,
    "load_pic": 113872,
    "get_pic_size": 113632,
    "find_pic": 111696,
    "capture": 132640,
}


class Dm(object):
    """按固定偏移直接调用 baidu.dll 的极简封装（仅用到的几个接口）"""

    def __init__(self, dll_path: str):
        if not os.path.exists(dll_path):
            raise SystemExit("找不到 baidu.dll: %s" % dll_path)
        dll_dir = os.path.dirname(os.path.abspath(dll_path))
        old_cwd = os.getcwd()
        # 加载期间切到 DLL 目录，保证其依赖能被找到；加载完立刻还原，避免影响调用方传相对路径
        os.chdir(dll_dir)
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ.get("PATH", "")
        try:
            self.lib = ctypes.WinDLL(dll_path)
        finally:
            os.chdir(old_cwd)
        base = self.lib._handle

        def fn(offset, restype, *argtypes):
            return ctypes.WINFUNCTYPE(restype, *argtypes)(base + offset)

        self._release = fn(_OFF["release"], None, ctypes.c_int)
        self._set_pic_pwd = fn(_OFF["set_pic_pwd"], ctypes.c_int, ctypes.c_int, ctypes.c_char_p)
        self._set_path = fn(_OFF["set_path"], ctypes.c_int, ctypes.c_int, ctypes.c_char_p)
        self._load_pic = fn(_OFF["load_pic"], ctypes.c_int, ctypes.c_int, ctypes.c_char_p)
        self._get_pic_size = fn(_OFF["get_pic_size"], ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p)
        self._find_pic = fn(_OFF["find_pic"], ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            ctypes.c_char_p, ctypes.c_char_p, ctypes.c_double, ctypes.c_int,
                            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))
        self._capture = fn(_OFF["capture"], ctypes.c_int,
                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                           ctypes.c_int, ctypes.c_char_p)

        self.obj = fn(_OFF["create"], ctypes.c_int)()
        if not self.obj:
            raise SystemExit("baidu.dll 初始化失败（Create 返回 0）")

    def set_path(self, path: str) -> int:
        return self._set_path(self.obj, os.path.abspath(path).encode("mbcs"))

    def set_pic_pwd(self, pwd: str) -> int:
        return self._set_pic_pwd(self.obj, pwd.encode("mbcs"))

    def load_pic(self, name: str) -> int:
        return self._load_pic(self.obj, name.encode("mbcs"))

    def pic_size(self, name: str):
        ptr = self._get_pic_size(self.obj, name.encode("mbcs"))
        if not ptr:
            return None
        txt = ctypes.string_at(ptr).decode("ascii", "ignore")
        try:
            w, h = txt.split(",")
            return int(w), int(h)
        except ValueError:
            return None

    def find_pic(self, x1, y1, x2, y2, name, delta="000000", sim=0.9, direction=0):
        x, y = ctypes.c_int(-1), ctypes.c_int(-1)
        rc = self._find_pic(self.obj, x1, y1, x2, y2, name.encode("mbcs"),
                            delta.encode("mbcs"), float(sim), direction,
                            ctypes.byref(x), ctypes.byref(y))
        if rc == 0:
            return x.value, y.value
        return None

    def capture(self, x1, y1, x2, y2, path) -> int:
        return self._capture(self.obj, x1, y1, x2, y2, path.encode("mbcs"))

    def close(self):
        if self.obj:
            self._release(self.obj)
            self.obj = 0


# ---------------------------------------------------------------- 图像读写
def read_bmp24(path):
    """读 24 位 BMP -> (w, h, 自顶向下 RGB bytes)"""
    with open(path, "rb") as f:
        d = f.read()
    if d[:2] != b"BM":
        raise ValueError("不是 BMP: %s" % path)
    off = struct.unpack_from("<I", d, 10)[0]
    w, h = struct.unpack_from("<ii", d, 18)
    bpp = struct.unpack_from("<H", d, 28)[0]
    if bpp == 32:
        pass
    elif bpp != 24:
        raise ValueError("不支持的位深 %d" % bpp)
    stride = ((w * bpp // 8 + 3) // 4) * 4
    bottom_up = h > 0
    h = abs(h)
    step = bpp // 8
    out = bytearray(w * h * 3)
    for y in range(h):
        sy = (h - 1 - y) if bottom_up else y
        base = off + sy * stride
        for x in range(w):
            p = base + x * step
            out[(y * w + x) * 3 + 0] = d[p + 2]
            out[(y * w + x) * 3 + 1] = d[p + 1]
            out[(y * w + x) * 3 + 2] = d[p + 0]
    return w, h, bytes(out)


def write_png(path, w, h, rgb):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- GDI+ 铺图
class GdiPlusLoader(object):
    """用 GDI+ 把任意格式图片（png/jpg/bmp）转成 HBITMAP"""

    def __init__(self):
        self.gp = ctypes.WinDLL("gdiplus.dll")
        token = ctypes.c_size_t(0)
        # GdiplusStartupInput: version=1, callback=NULL, suppress=0, hook=0
        buf = ctypes.create_string_buffer(24)
        struct.pack_into("<I", buf, 0, 1)
        status = self.gp.GdiplusStartup(ctypes.byref(token), buf, None)
        if status != 0:
            raise SystemExit("GdiplusStartup 失败 %d" % status)
        self.token = token.value

    def load(self, path):
        bmp = ctypes.c_void_p()
        if self.gp.GdipCreateBitmapFromFile(ctypes.c_wchar_p(path), ctypes.byref(bmp)) != 0 or not bmp:
            raise SystemExit("GDI+ 无法读取图片: %s" % path)
        w, h = ctypes.c_uint(0), ctypes.c_uint(0)
        self.gp.GdipGetImageWidth(bmp, ctypes.byref(w))
        self.gp.GdipGetImageHeight(bmp, ctypes.byref(h))
        hbmp = ctypes.c_void_p()
        self.gp.GdipCreateHBITMAPFromBitmap(bmp, ctypes.byref(hbmp), ctypes.c_uint(0xFFFFFFFF))
        self.gp.GdipDisposeImage(bmp)
        return hbmp, w.value, h.value


_WNDPROCS = []  # 必须持有窗口过程回调的引用，否则窗口一收到消息就访问违例


def make_window(w, h, title="pic-locate"):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                    ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                    ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

    proc = WNDPROC(lambda hw, msg, wp, lp: user32.DefWindowProcW(hw, msg, wp, lp))
    _WNDPROCS.append(proc)
    cls = "piclocate_%d" % os.getpid()
    wc = WNDCLASSW()
    wc.lpfnWndProc = proc
    wc.hInstance = kernel32.GetModuleHandleW(None)
    wc.lpszClassName = cls
    wc.hbrBackground = ctypes.cast(6, wt.HBRUSH)
    user32.RegisterClassW(ctypes.byref(wc))
    # WS_POPUP | WS_VISIBLE | WS_EX_TOPMOST
    hwnd = user32.CreateWindowExW(0x8 | 0x20, cls, title, 0x80000000,
                                  0, 0, w, h, None, None, wc.hInstance, None)
    user32.ShowWindow(hwnd, 5)
    user32.UpdateWindow(hwnd)
    return hwnd, user32


def paint_window(hwnd, user32, hbmp, w, h):
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    old = gdi32.SelectObject(mem, hbmp)
    gdi32.BitBlt(hdc, 0, 0, w, h, mem, 0, 0, 0x00CC0020)  # SRCCOPY
    gdi32.SelectObject(mem, old)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)


# ---------------------------------------------------------------- 业务
def resolve(path, candidates, label, extra=None):
    if path:
        if not os.path.exists(path):
            raise SystemExit("%s 不存在: %s" % (label, path))
        return os.path.abspath(path)
    for c in list(candidates) + list(extra or ()):
        if c and os.path.exists(c):
            return os.path.abspath(c)
    raise SystemExit("未能自动定位 %s，请用参数显式指定" % label)


def list_names(set_dir, keyword=None):
    names = [n for n in os.listdir(set_dir) if n.lower().endswith(".bmp")]
    names.sort()
    if keyword:
        keys = [k for k in keyword.split(",") if k]
        names = [n for n in names if any(k in n for k in keys)]
    return names


def log(*a):
    print(*a)
    sys.stdout.flush()


def emit(dm, rect, out_dir, name, results):
    """rect=(x1,y1,x2,y2) 命中区域 -> 裁成 PNG"""
    x1, y1, x2, y2 = rect
    tmp = os.path.join(out_dir, "_tmp_capture.bmp")
    # 大漠的 Capture 返回 1 表示成功、0 表示失败
    if not dm.capture(x1, y1, x2, y2, tmp) or not os.path.exists(tmp):
        results.append((name, "capture_failed", None))
        log("  [capture_failed] %s" % name)
        return
    try:
        w, h, rgb = read_bmp24(tmp)
        dst = os.path.join(out_dir, os.path.splitext(name)[0] + ".png")
        write_png(dst, w, h, rgb)
        results.append((name, "ok", "%dx%d" % (w, h)))
        log("  [OK] %-36s %dx%d @(%d,%d)" % (name, w, h, x1, y1))
    except Exception as exc:  # noqa: BLE001
        results.append((name, "convert_failed", str(exc)))
        log("  [convert_failed] %s : %s" % (name, exc))
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def run(args):
    set_dir = resolve(args.set, DEFAULT_SET_CANDIDATES, "模板目录")
    dll = resolve(args.dll, DEFAULT_DLL_CANDIDATES, "baidu.dll")
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    dm = Dm(dll)
    if dm.set_path(set_dir) != 1:
        print("[警告] SetPath 返回非 1，路径可能无效")
    if dm.set_pic_pwd(args.pwd) != 1:
        print("[警告] SetPicPwd 返回非 1")

    names = list_names(set_dir, args.keyword)
    if args.limit:
        names = names[: args.limit]

    if args.cmd == "list":
        log("模板目录: %s" % set_dir)
        log("%-40s %s" % ("名称", "尺寸"))
        for n in names:
            sz = dm.pic_size(n)
            log("%-40s %s" % (n, "%dx%d" % sz if sz else "?"))
        log("共 %d 张" % len(names))
        # 不在此处 Release：baidu.dll 的 ReleaseObj 会访问违例，依赖 __main__ 的硬退出
        return 0

    results = []
    if args.cmd == "screen":
        sceen_w, sceen_h = screen_size()
        log("屏幕 %dx%d，开始在屏幕上搜索 %d 张模板..." % (sceen_w, sceen_h, len(names)))
        for n in names:
            sz = dm.pic_size(n)
            if not sz:
                results.append((n, "no_size", None))
                continue
            w, h = sz
            hit = dm.find_pic(0, 0, sceen_w, sceen_h, n, args.delta, args.sim, 0)
            if hit:
                emit(dm, (hit[0], hit[1], hit[0] + w, hit[1] + h), out_dir, n, results)
            else:
                results.append((n, "miss", None))
                log("  [miss] %s" % n)
            time.sleep(args.gap)
    else:  # shot
        gp = GdiPlusLoader()
        hwnd = None
        user32 = None
        cur = None
        for shot in args.shot:
            shot = os.path.abspath(shot)
            hbmp, sw, sh = gp.load(shot)
            if hwnd is None:
                hwnd, user32 = make_window(sw, sh)
                cur = (sw, sh)
            elif (sw, sh) != cur:
                try:
                    user32.DestroyWindow(hwnd)
                except Exception:  # noqa: BLE001
                    pass
                hwnd, user32 = make_window(sw, sh)
                cur = (sw, sh)
            paint_window(hwnd, user32, hbmp, sw, sh)
            time.sleep(args.settle)
            log("[截图] %s  %dx%d" % (os.path.basename(shot), sw, sh))
            for n in names:
                if any(r[0] == n and r[1] == "ok" for r in results):
                    continue
                sz = dm.pic_size(n)
                if not sz:
                    results.append((n, "no_size", None))
                    continue
                w, h = sz
                hit = dm.find_pic(0, 0, sw, sh, n, args.delta, args.sim, 0)
                if hit:
                    emit(dm, (hit[0], hit[1], hit[0] + w, hit[1] + h), out_dir, n, results)
                elif not any(r[0] == n for r in results):
                    results.append((n, "miss", None))
                    log("  [miss] %s" % n)
                time.sleep(args.gap)
        if hwnd and user32:
            try:
                user32.DestroyWindow(hwnd)
            except Exception:  # noqa: BLE001
                pass

    ok = [r for r in results if r[1] == "ok"]
    bad = [r for r in results if r[1] != "ok"]
    log("\n==== 结果 ====")
    log("成功 %d / %d 张 -> %s" % (len(ok), len(results), out_dir))
    if bad:
        log("未取得 %d 张:" % len(bad))
        for n, st, info in bad:
            log("  [%-14s] %s" % (st, n))
        if len(ok) == 0:
            log("\n提示：全部未命中，通常是当前分辨率与「%s」这套素材不一致。"
                "可换 --set 指向另一套（data7 / data10），或用与游戏同分辨率的截图。"
                % os.path.basename(set_dir))
    return 0 if ok else 1


def set_dpi_aware():
    """必须在任何坐标计算之前调用，否则系统缩放下截取位置会偏"""
    try:
        ctypes.WinDLL("user32").SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


def screen_size():
    return ctypes.WinDLL("user32").GetSystemMetrics(0), ctypes.WinDLL("user32").GetSystemMetrics(1)


def main(argv=None):
    p = argparse.ArgumentParser(description="用大漠定位能力把加密素材还原成 PNG")
    p.add_argument("cmd", choices=["list", "screen", "shot"], help="list=看清单, screen=抓屏幕, shot=抓截图")
    p.add_argument("--set", help="模板目录（原项目 data7 / data10）")
    p.add_argument("--dll", help="baidu.dll 路径")
    p.add_argument("--out", default=".", help="PNG 输出目录")
    p.add_argument("--pwd", default=DEFAULT_PWD, help="图片密码（默认 8023）")
    p.add_argument("--keyword", help="按名称过滤，逗号分隔，如：凌霄,团练")
    p.add_argument("--shot", action="append", default=[], help="截图路径，可重复")
    p.add_argument("--all", action="store_true", help="不过滤，处理全部")
    p.add_argument("--sim", type=float, default=0.9, help="相似度（默认 0.9）")
    p.add_argument("--delta", default="000000", help="颜色容差（默认 000000）")
    p.add_argument("--gap", type=float, default=0.0, help="每张之间的间隔秒")
    p.add_argument("--settle", type=float, default=0.35, help="截图铺好后等待秒")
    p.add_argument("--limit", type=int, default=0, help="只处理前 N 张（调试用）")
    args = p.parse_args(argv)

    if struct.calcsize("P") * 8 != 32:
        raise SystemExit("本工具必须用 32 位 Python 运行（baidu.dll 是 32 位）。\n"
                         "当前是 %d 位。" % (struct.calcsize("P") * 8))
    set_dpi_aware()
    if args.cmd == "shot" and not args.shot:
        raise SystemExit("shot 模式需要至少一个 --shot")
    return run(args)


if __name__ == "__main__":
    _code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # baidu.dll 在解释器卸载阶段容易访问违例，直接硬退出绕过
    os._exit(_code if isinstance(_code, int) else 0)
