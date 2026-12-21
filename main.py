import ctypes
import sys

from PySide6.QtWidgets import QApplication
from DeskFunc.QtConnect.connect import TaskConnect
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
    """使用tkinter弹窗提示用户选择DPI模式"""
    try:
        import tkinter as tk
        import ttkbootstrap as ttk
        from ttkbootstrap import Style

        # 创建样式，但不使用会创建主窗口的 Style.master
        root = tk.Tk()
        root.withdraw()  # 隐藏主窗口
        style = Style(theme='flatly')

        # 创建独立的对话框窗口
        dialog = tk.Toplevel(root)
        dialog.title("DPI模式选择")
        dialog.resizable(False, False)

        # 设置窗口为模态
        dialog.transient()
        dialog.grab_set()

        # 居中显示对话框
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (420 // 2)
        y = (dialog.winfo_screenheight() // 2) - (200 // 2)
        dialog.geometry(f"420x300+{x}+{y}")

        # 主框架
        main_frame = ttk.Frame(dialog, padding="20 20 20 10")
        main_frame.pack(fill="both", expand=True)
        # 添加消息文本
        message_text = ("【特别注意】：\n"
                        "此脚本只支持【经典模式】\n"
                        "【极致模式】将无法使用涉及鼠标相关的功能。谨慎选择。\n\n"
                        "【如何查看自己的游戏设置】：\n"
                        "1： 游戏默认为“经典模式”\n"
                        "2：打开游戏登录界面-->右下角“游戏设置”-->“游戏窗口缩放设置”\n"
                        "游戏的缩放设置需要与此脚本的DPI设置保持一致。不然脚本的识别会出现误差。")
        label = ttk.Label(main_frame,
                          text=message_text,
                          wraplength=380,
                          justify="left",
                          font=("微软雅黑", 10))
        label.pack(pady=(0, 20))

        # 按钮框架
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(pady=10)

        # 返回值变量
        result = tk.IntVar(value=0)

        # 经典模式按钮
        def choose_classic():
            result.set(0)
            root.quit()
            root.destroy()

        # 极致模式按钮
        def choose_extreme():
            result.set(2)
            root.quit()
            root.destroy()

        # 创建样式化的按钮
        classic_btn = ttk.Button(button_frame,
                                 text="经典模式(推荐使用)",
                                 command=choose_classic,
                                 width=15,
                                 bootstyle="success")  # 绿色主题
        classic_btn.pack(side="left", padx=10)
        extreme_btn = ttk.Button(button_frame,
                                 text="极致模式(不推荐)",
                                 command=choose_extreme,
                                 width=15,
                                 bootstyle="primary")  # 蓝色主题
        extreme_btn.pack(side="left", padx=10)
        # 处理窗口关闭事件
        def on_closing():
            result.set(0)  # 默认选择经典模式
            root.quit()
            root.destroy()

        dialog.protocol("WM_DELETE_WINDOW", on_closing)

        # 启动事件循环
        root.mainloop()

        # 获取用户选择的模式
        mode = result.get()

        # 销毁根窗口
        try:
            root.destroy()
        except tk.TclError:
            pass  # 窗口可能已经销毁

        # 保存用户选择
        save_dpi_config(mode)
        return mode
    except Exception as e:
        # 如果tkinter不可用，默认返回经典模式
        print(f"创建选择对话框失败: {e}")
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

    w.setWindowTitle(f"九阴日常助手({mode_name})")

    w.log_print(f"当前DPI模式: 【{mode_name}】\n请确保游戏游戏设置与此脚本的DPI缩放设置一致。\n")

    if get_log_file is not None:
        try:
            w.log_print(f"运行日志文件: {get_log_file()}")
        except Exception:
            pass

    w.log_print(f"更新日期: 2026-12-19\n"
                "更新内容: \n"
                "1、视觉识别核心改用 Rust 实现（jiuyin_vision.dll）：AVX-512 VNNI 点积 + 多模板并行，\n"
                "   ROI 场景模板匹配快约 1.5~2.6 倍；只对 ROI 区域做灰度化，省掉整帧颜色转换\n"
                "   （没有 AVX-512 VNNI 的电脑自动回退原 OpenCV 路径，性能不变）\n"
                "2、新增“自动喝酒(练酒量)”任务：背包里右键喝酒，按酒量档位(小15/中25/大35/海量45秒)或固定间隔等下一碗防醉\n"
                "3、喝酒设置：可勾选二锅头/富春水/葡萄酒、改开包键、每碗等待秒数、最多喝几碗(0不限)\n"
                "4、酒名模板放 Resources/ImageTemplate/PicDrinkWine/，缺模板的酒种自动跳过，三种都缺时提示后正常结束\n"
                "5、团练/授业：按键匹配后加一道灰度复核，压掉“没这个按键却当成按键”的误识别\n"
                "6、团练/授业：连续几轮一个按键都没识别到时，改用自适应阈值再找一遍（夜间不再整条栏都找不到）\n"
                "7、幽灵键鼠改成进程级单例：反复取用不再重复建对象，驱动重新加载后所有调用方一起生效\n"
                "8、世界竞拍：扫描间隔 0.5 秒 + 整屏只预处理一次并发匹配，不再空转吃满一个核\n"
                "9、挑战点兑换：每轮只截一次图，鼠标移动/按下释放压到最低，默认档位改为极速\n"
                "10、日志每分钟输出一次进程 CPU 占用，任何任务都能直接看数")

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
