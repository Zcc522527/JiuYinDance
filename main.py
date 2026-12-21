import ctypes
import sys

from PySide6.QtWidgets import QApplication
from DeskFunc.QtConnect.connect import TaskConnect
from DeskPage.mainPage import APP_STYLE
from Utils.version import APP_NAME, APP_TITLE, APP_VERSION
import configparser
import os

# 打包为无控制台(GUI)模式时,标准输出为None,兜底避免print/日志报错
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def load_dpi_config():
    """加载DPI配置

    用 interpolation=None：app_config.ini 里 [performance] 的 dance_roi 带 % 号，
    默认插值器会把它当变量名解析，一读就抛异常，连带 dpi_mode 都读不出来。
    """
    config = configparser.ConfigParser(interpolation=None)
    config_file = "app_config.ini"

    if os.path.exists(config_file):
        config.read(config_file, encoding="utf-8")
        return config.getint('display', 'dpi_mode', fallback=2)
    else:
        # 配置文件不存在时弹窗提示用户选择
        return prompt_dpi_mode_selection()


def prompt_dpi_mode_selection():
    """首次运行（没有 app_config.ini）时用 tkinter 选择界面缩放模式。

    只用标准库 tkinter，不依赖 ttkbootstrap，保证新构建首次启动也能弹出选择框。
    """
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()

        dialog = tk.Toplevel(root)
        dialog.title("界面缩放模式（首次运行）")
        dialog.resizable(False, False)
        dialog.transient()
        dialog.grab_set()

        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (440 // 2)
        y = (dialog.winfo_screenheight() // 2) - (210 // 2)
        dialog.geometry(f"440x210+{x}+{y}")

        message_text = (
            "请选择与游戏「游戏窗口缩放设置」一致的界面缩放模式：\n\n"
            "· 经典模式（推荐）：游戏默认设置，对应「游戏设置 → 游戏窗口缩放设置 = 经典」\n"
            "· 极致模式：仅当游戏使用极致模式缩放时选择，部分鼠标相关功能可能失效\n\n"
            "脚本按屏幕像素识别图标，两处缩放不一致会导致识别不到。\n"
            "之后可在菜单「配置 → 界面缩放模式」里切换，重启程序生效。"
        )
        label = tk.Label(dialog, text=message_text, justify="left", wraplength=400,
                         font=("Microsoft YaHei", 10))
        label.pack(padx=16, pady=(14, 10))

        button_frame = tk.Frame(dialog)
        button_frame.pack(pady=8)

        result = tk.IntVar(value=0)

        def choose_classic():
            result.set(0)
            root.quit()

        def choose_extreme():
            result.set(2)
            root.quit()

        classic_btn = tk.Button(button_frame, text="经典模式（推荐）", width=18,
                                command=choose_classic)
        classic_btn.pack(side="left", padx=10)
        extreme_btn = tk.Button(button_frame, text="极致模式", width=14,
                                command=choose_extreme)
        extreme_btn.pack(side="left", padx=10)

        dialog.protocol("WM_DELETE_WINDOW", choose_classic)

        root.mainloop()

        mode = result.get()
        try:
            root.destroy()
        except Exception:
            pass
        save_dpi_config(mode)
        return mode
    except Exception as e:
        print(f"创建界面缩放选择对话框失败: {e}，默认使用经典模式")
        save_dpi_config(0)
        return 0


def save_dpi_config(mode):
    """保存DPI配置（只改 display 段，保留 performance 等用户自己的设置）"""
    config = configparser.ConfigParser(interpolation=None)
    if os.path.exists("app_config.ini"):
        try:
            config.read("app_config.ini", encoding="utf-8")
        except Exception:
            pass
    if not config.has_section("display"):
        config.add_section("display")
    config.set("display", "dpi_mode", str(mode))

    with open("app_config.ini", "w", encoding="utf-8") as f:
        config.write(f)

def get_current_dpi_mode():
    """获取当前DPI模式"""
    return load_dpi_config()


def restart_application():
    """重启应用程序"""
    import subprocess
    subprocess.Popen([sys.executable] + sys.argv)
    QApplication.quit()


def _selfcheck_report_path() -> str:
    base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                        "JiuYinDance", "logs")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "selfcheck.txt")


def run_selfcheck() -> int:
    """打包产物自检：验证裁剪后的包体里 CV/OCR/Qt 是否都还能用。

    用法：JiuYinDance.exe --selfcheck
    结果写到 %LOCALAPPDATA%\\JiuYinDance\\logs\\selfcheck.txt
    """
    import time
    import traceback

    lines = [f"===== 自检 {time.strftime('%Y-%m-%d %H:%M:%S')} ====="]
    failed = 0

    def step(name, fn):
        nonlocal failed
        started = time.perf_counter()
        try:
            detail = fn()
            lines.append(f"[OK]   {name}: {detail}   ({time.perf_counter() - started:.2f}s)")
        except Exception as exc:
            failed += 1
            lines.append(f"[FAIL] {name}: {exc}   ({time.perf_counter() - started:.2f}s)")
            lines.append(traceback.format_exc())

    def _rss_mb() -> float:
        try:
            import psutil
            return psutil.Process().memory_info().rss / 1024 / 1024
        except Exception:
            return 0.0

    def _basic():
        import numpy as np
        import cv2
        gray = cv2.cvtColor(np.zeros((120, 300, 3), dtype=np.uint8), cv2.COLOR_BGR2GRAY)
        return f"cv2 {cv2.__version__} / numpy {np.__version__} / gray {gray.shape}"

    def _match():
        import cv2
        import numpy as np
        from Utils.ImageUtils.FindImageTemplate import find_all_template
        from Utils.loadResources import GetConfig

        path = GetConfig().get_dance_grey_pic().dance_Up
        if not os.path.exists(path):
            raise RuntimeError(f"模板图片不存在: {path}")
        tpl = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        h, w = tpl.shape[:2]
        frame = np.full((max(400, h + 200), max(600, w + 200), 3), 30, dtype=np.uint8)
        frame[120:120 + h, 200:200 + w] = tpl[:, :, :3]
        result = find_all_template(frame, tpl, threshold=0.8, max_cnt=1, to_gray=True)
        if not result:
            raise RuntimeError("模板匹配没找到")
        x, y = result[0]["result"]
        if abs(x - (200 + w / 2)) > 2 or abs(y - (120 + h / 2)) > 2:
            raise RuntimeError(f"匹配位置偏差过大: ({x}, {y})")
        return f"{os.path.basename(path)} 匹配度 {result[0]['confidence']:.3f}"

    def _ocr():
        import cv2
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        from Utils.ImageUtils.FindImageOCR import FindPicOCR

        font_path = next((p for p in ("C:/Windows/Fonts/msyh.ttc",
                                      "C:/Windows/Fonts/simhei.ttf",
                                      "C:/Windows/Fonts/arial.ttf") if os.path.exists(p)), None)
        if font_path is None:
            raise RuntimeError("系统没有可用字体")
        before = _rss_mb()
        img = Image.new("RGB", (480, 160), (255, 255, 255))
        ImageDraw.Draw(img).text((40, 45), "12345", font=ImageFont.truetype(font_path, 56),
                                 fill=(0, 0, 0))
        arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        ocr = FindPicOCR()
        pos = ocr.find_ocr(arr, "123")
        if pos is None:
            texts = [item.ocr_text for item in ocr.text_sys.detect_and_ocr(arr)]
            raise RuntimeError(f"未识别出 123，实际识别到: {texts}")
        return f"识别 123 @ {pos}，引擎占用 +{_rss_mb() - before:.0f}MB"

    def _qt():
        from PySide6 import QtCore
        app = QApplication.instance() or QApplication(sys.argv[:1])
        w = QtCore.QSize(120, 60)
        return f"Qt {QtCore.qVersion()} / 画布 {w.width()}x{w.height()}"

    def _driver():
        from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse
        for name in ("move_mouse_to", "press_mouse_left_button", "release_mouse_left_button"):
            if not hasattr(SetGhostMouse, name):
                raise RuntimeError(f"驱动缺少方法 {name}")
        return "幽灵键鼠接口完整"

    step("基础成像(cv2/numpy)", _basic)
    step("模板匹配", _match)
    step("文字识别(OCR)", _ocr)
    step("界面框架(Qt)", _qt)
    step("鼠标驱动", _driver)

    lines.append("")
    lines.append(f"结论: {'全部通过' if failed == 0 else f'{failed} 项失败'}")
    report = "\n".join(lines)
    path = _selfcheck_report_path()
    with open(path, "w", encoding="utf-8") as f:
        f.write(report + "\n")
    print(report)
    print(f"\n报告: {path}")
    return 0 if failed == 0 else 1


def _start_perf_reporter(window):
    """
    每 60 秒往日志里写一行进程 CPU 占用。

    time.process_time() 是这个进程（所有线程）累计消耗的 CPU 时间，
    除以真实经过的时间就是"平均占了几个核"（1.00 = 吃满一个核）。
    只在有界面时启动，异常一律吞掉——性能日志不能影响主流程。
    """
    import time as _time

    from PySide6.QtCore import QTimer

    state = {"cpu": _time.process_time(), "wall": _time.time()}

    def _tick():
        now = _time.time()
        wall = now - state["wall"]
        if wall < 60:
            return
        cpu = _time.process_time() - state["cpu"]
        state["cpu"], state["wall"] = _time.process_time(), now
        try:
            window.log_print(f"性能：近 {wall:.0f} 秒进程平均占用 {cpu / wall:.2f} 个 CPU 核"
                             f"（含界面与所有任务线程）")
        except Exception:
            pass

    timer = QTimer(window)
    timer.timeout.connect(_tick)
    timer.start(5000)
    return timer


if __name__ == '__main__':

    if "--selfcheck" in sys.argv:
        sys.exit(run_selfcheck())

    # 加载配置并设置DPI感知模式
    dpi_mode: int = load_dpi_config()

    # 显式告知Qt使用与下方手动设置一致的DPI感知级别。
    # Qt6.5+默认会尝试设置PerMonitorV2,而进程DPI感知只能设置一次,
    # 会产生 "SetProcessDpiAwarenessContext() failed: 拒绝访问" 警告,此处规避。
    # 注意:dpiawareness 参数只接受数字 0=不感知/1=系统/2=逐显示器,字符串值会被拒绝
    if dpi_mode in (0, 1, 2):
        os.environ.setdefault(
            "QT_QPA_PLATFORM",
            "windows:dpiawareness=%d" % dpi_mode,
        )

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(dpi_mode)
    except Exception as e:
        print(f"设置DPI模式失败: {e}")

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # 启动运行日志（写到 %LOCALAPPDATA%/JiuYinDance/logs/run_日期.log）
    try:
        from Utils.runLogger import start_session, get_log_file
        start_session()
    except Exception:
        get_log_file = None

    w = TaskConnect()

    # 可以在界面中显示当前DPI模式
    mode_name = "极致模式" if dpi_mode == 2 else "经典模式"

    w.setWindowTitle(f"{APP_NAME}({mode_name}) v{APP_VERSION}")
    app.setStyleSheet(APP_STYLE)

    w.log_print(f"{APP_TITLE} 已启动 · 界面缩放：{mode_name}（需与游戏「游戏窗口缩放设置」一致）")
    if get_log_file is not None:
        try:
            w.log_print(f"运行日志：{get_log_file()}")
        except Exception:
            pass
    w.log_print("步骤：① 选任务　② 勾游戏窗口　③ 开始执行；鼠标中键或「停止」按钮可随时停止")
    w.log_print("操作说明与常见问题见「帮助 → 功能说明」，完整更新见「帮助 → 更新日志」")

    w.show()

    # 每分钟在日志里报一次整个进程的 CPU 占用（界面 + 所有任务线程）。
    # 这样不管跑的是团练、押镖、竞拍还是拾取，都能直接看出到底吃了多少 CPU，
    # 而不用去任务管理器猜。
    try:
        _start_perf_reporter(w)
    except Exception:
        pass

    app.exec()

    # 走到这里说明窗口已正常关闭(closeEvent里已停止线程并关闭设备)。
    # 直接终止进程,跳过 onnxruntime/opencv 等大型模块的缓慢卸载,
    # 避免关闭程序时整机卡顿。
    os._exit(0)
