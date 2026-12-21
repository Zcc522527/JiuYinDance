"""
素材工具：截取游戏窗口画面 -> 框选 -> 保存为模板图，并可测试模板匹配度。

为什么要用这个工具而不是外部截图软件：
程序识别时用的是 GDI BitBlt 直接抓取游戏窗口客户区，与外部截图工具
（微信/QQ/系统截图）拿到的画面在缩放、色彩、DPI 处理上可能不一致，
导致"看得清却匹配不到"。用本工具取的图与识别时完全同源，匹配率最高。
"""
import os
import time

import cv2
import numpy as np
from PySide6 import QtWidgets, QtGui, QtCore
from PySide6.QtCore import Qt, Signal

from Utils.FindWindowsImage import WindowsHandle, WindowsCapture
from Utils.ImageUtils.FindImageTemplate import find_all_template
from Utils.projectPath import PathUtil


TEMPLATE_DIR_NAME = "ImageTemplate/PicXiaLuXiangFeng"

# 模板文件 -> 界面上的说明（顺序即操作顺序）
TEMPLATE_LIST = [
    ("pic_my_fight.png", "① 我的战斗（游戏界面上的入口图标）"),
    ("pic_xia_lu.png", "② 狭路相逢"),
    ("pic_match_fight.png", "③ 匹配战斗"),
    ("pic_click_icon.png", "④ 匹配弹窗图标"),
    ("pic_confirm.png", "⑤ 确定（进入）"),
    ("pic_quit.png", "⑥ 退出"),
    ("pic_confirm2.png", "⑦ 确定（确认退出）"),
]

# 凌霄城单人挑战：按"报名 -> 开打 -> 战斗 -> 结算"的实际界面顺序排列
LINGXIAO_TEMPLATE_LIST = [
    ("dialog_anchor.png", "01 武师对话框锚点（标题栏或边框上一段固定图案）"),
    ("sect_gb.png", "02 门派徽记：丐帮"),
    ("sect_jzt.png", "03 门派徽记：君子堂"),
    ("sect_tm.png", "04 门派徽记：唐门"),
    ("sect_sl.png", "05 门派徽记：少林"),
    ("sect_em.png", "06 门派徽记：峨眉"),
    ("sect_kl.png", "07 门派徽记：昆仑派"),
    ("sect_mj.png", "08 门派徽记：明教"),
    ("sect_jlg.png", "09 门派徽记：极乐谷"),
    ("sect_wd.png", "10 门派徽记：武当"),
    ("sect_jyw.png", "11 门派徽记：锦衣卫"),
    ("already_done.png", "12 已挑战过（徽记右侧的灰字/标记）"),
    ("btn_challenge.png", "13 我要挑战"),
    ("btn_compete.png", "14 技艺比拼"),
    ("btn_quit.png", "15 退出"),
    ("no_points.png", "16 挑战点不足（提示文字）"),
    ("in_fight.png", "17 进入战斗标记（目标头像/战斗状态栏）"),
    ("hp_full.png", "18 目标血条-满（正常血量时的样子）"),
    ("hp_low.png", "19 目标血条-低（残血/空血时的样子）"),
    ("boss_dead.png", "20 对象已死亡"),
    ("win.png", "21 战斗胜利"),
    ("settle_done.png", "22 完成挑战（结算界面标题）"),
    ("claim.png", "23 领取奖励"),
]

# ---------------------------------------------------------------- 凌霄城截图向导
# 23 张图分散在 4 个界面里。向导按"界面顺序 + 界面内位置"排好，
# 每步只提示一张，截完自动跳下一步，避免来回找。
LINGXIAO_SCREENS = {
    1: "① 武师对话框（十大门派列表）",
    2: "② 选中门派后的挑战按钮",
    3: "③ 战斗场景（BOSS 血条）",
    4: "④ 结算界面",
}

# 文件名 -> (界面序号, 是否必需, 参考尺寸, 框选要点)
LINGXIAO_GUIDE = {
    "dialog_anchor.png": (1, True, "约 30~60 × 12~18",
        "框一块**不会变**的图案：标题栏“凌霄城”三个字，或列表外框的一段直边、"
        "一个装饰角。\n不要框门派名字或数字——那些内容会变，锚点就失效了。"),
    "sect_gb.png": (1, True, "约 28~30 × 11",
        "框丐帮的**圆形徽记本身**，不要把右边的门派名字框进来。\n"
        "徽记之间长得很像，所以只框圆心那一块最独特的图案，别框整圈。"),
    "sect_jzt.png": (1, True, "约 44 × 11", "框君子堂徽记本体，同上。"),
    "sect_tm.png": (1, True, "约 28 × 11", "框唐门徽记本体，同上。"),
    "sect_sl.png": (1, True, "约 28 × 11", "框少林徽记本体，同上。"),
    "sect_em.png": (1, True, "约 28 × 11", "框峨眉徽记本体，同上。"),
    "sect_kl.png": (1, True, "约 44 × 11", "框昆仑派徽记本体，同上。"),
    "sect_mj.png": (1, True, "约 29 × 11", "框明教徽记本体，同上。"),
    "sect_jlg.png": (1, True, "约 43 × 11", "框极乐谷徽记本体，同上。"),
    "sect_wd.png": (1, True, "约 29 × 11", "框武当徽记本体，同上。"),
    "sect_jyw.png": (1, True, "约 44 × 11", "框锦衣卫徽记本体，同上。"),
    "already_done.png": (1, False, "约 79 × 13",
        "框徽记**右侧**那句“已挑战过”的灰字。\n"
        "要求：界面上必须有一个本周已挑战过的门派，否则这句不会出现，"
        "这一步可以先跳过（不影响运行，只是不会自动跳过已打完的门派）。"),
    "btn_challenge.png": (2, True, "约 61 × 11",
        "框“我要挑战”四个字，带上按钮底色，不要框到按钮外框的装饰。"),
    "btn_compete.png": (2, True, "约 51 × 12",
        "框“技艺比拼”四个字，同上。"),
    "btn_quit.png": (2, True, "约 18 × 38",
        "框“退出”那个竖排/角落按钮本体。①②两个界面里都有，哪个清晰框哪个。"),
    "no_points.png": (2, False, "约 78 × 13",
        "框“挑战点不足”的提示文字。\n"
        "只有挑战点不够时才会弹出来，平时截不到，可以先跳过。"),
    "in_fight.png": (3, False, "约 20~40 × 20~40",
        "框屏幕上**目标头像**或战斗状态栏里一个固定不变的标记，"
        "用来判断“已经进入战斗了”。"),
    "hp_full.png": (3, False, "约 14 × 4 起",
        "BOSS **满血**时，框血条里一小段固定的满格纹理（左端最稳）。\n"
        "只框一小段就行，框整条会因为血量变化而失配。"),
    "hp_low.png": (3, False, "约 12 × 4 起",
        "等 BOSS **残血**、血条快空时，框同一位置的一小段（空/红的那段）。"),
    "boss_dead.png": (3, False, "约 20~40 × 20~40",
        "BOSS 倒地或血条消失那一下，框目标头像上方/血条位置的死亡标记。"),
    "win.png": (4, False, "约 62 × 13", "结算界面框“战斗胜利”字样。"),
    "settle_done.png": (4, False, "约 63 × 13",
        "结算界面框“完成挑战”标题。与上一张二选一命中即可，两张都截更稳。"),
    "claim.png": (4, False, "约 26 × 27",
        "结算界面框“领取奖励”按钮本体。缺这张时结算会少点一次领奖。"),
}

# 每个模板集可选的向导表；没有就不显示向导条
TEMPLATE_GUIDES = {
    "凌霄城挑战": LINGXIAO_GUIDE,
}

# 自动喝酒：只需截背包里酒名那一小块文字
DRINK_WINE_TEMPLATE_LIST = [
    ("二锅头.png", "① 酒名：二锅头（背包里酒名那一小行字）"),
    ("富春水.png", "② 酒名：富春水"),
    ("葡萄酒.png", "③ 酒名：葡萄酒"),
]

# 多套模板集：素材工具里可以切换，避免为一个玩法单独做一套工具
TEMPLATE_SETS: dict = {
    "狭路相逢": {"dir": TEMPLATE_DIR_NAME, "items": TEMPLATE_LIST},
    "凌霄城挑战": {"dir": "ImageTemplate/PicLingXiao", "items": LINGXIAO_TEMPLATE_LIST},
    "自动喝酒": {"dir": "ImageTemplate/PicDrinkWine", "items": DRINK_WINE_TEMPLATE_LIST},
}
DEFAULT_TEMPLATE_SET = "狭路相逢"

# 认为"可用"的匹配度阈值，与业务代码保持一致
MATCH_THRESHOLD = 0.85


def _load_template_rgb(img_path: str) -> np.ndarray:
    """
    加载模板并转为 3 通道 RGB（必须与业务类 findXiaLuXiangFeng._load_pic 一致）
    """
    try:
        if not os.path.exists(img_path):
            return None
        img = cv2.imdecode(np.fromfile(img_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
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


class ImageCanvas(QtWidgets.QLabel):
    """可拖拽框选的图片画布（显示时按比例缩放，坐标换算回原图）"""

    selection_changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        # 边框改成在 paintEvent 里自己画，避免 stylesheet 的 border 把内容区
        # 往里挤 1 像素，导致鼠标坐标和图片坐标对不上
        self.setStyleSheet("background-color: #202020;")
        self._qimage: QtGui.QImage = None
        self._pixmap: QtGui.QPixmap = None
        self._scale: float = 1.0
        self._origin = None
        self._current = None

    def set_image(self, qimage: QtGui.QImage, max_w: int = 920, max_h: int = 460):
        """设置要显示的图片，并自动缩放到合适大小"""
        if qimage is None or qimage.isNull():
            self._qimage = None
            self._pixmap = None
            self.setFixedSize(1, 1)
            self.update()
            return
        self._qimage = qimage
        w, h = qimage.width(), qimage.height()
        self._scale = min(1.0, max_w / max(w, 1), max_h / max(h, 1))
        disp_w, disp_h = max(1, int(round(w * self._scale))), max(1, int(round(h * self._scale)))
        # 用上面算好的尺寸直接缩放，KeepAspectRatio 可能会再取整一次，
        # 让显示尺寸和我们记的 _scale 对不上
        pix = QtGui.QPixmap.fromImage(qimage).scaled(
            disp_w, disp_h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self._pixmap = pix
        if disp_w > 0:
            self._scale = disp_w / w     # 以实际显示宽度为准，框选坐标换算更准
        self.setFixedSize(disp_w, disp_h)
        self._origin = None
        self._current = None
        self.update()

    def clear_selection(self):
        self._origin = None
        self._current = None
        self.update()

    def _to_image_pos(self, pos: QtCore.QPoint):
        """控件坐标 -> 原图坐标"""
        if self._qimage is None or self._scale <= 0:
            return None
        x = int(pos.x() / self._scale)
        y = int(pos.y() / self._scale)
        x = max(0, min(x, self._qimage.width() - 1))
        y = max(0, min(y, self._qimage.height() - 1))
        return x, y

    def mousePressEvent(self, event):
        if self._qimage is None or event.button() != Qt.MouseButton.LeftButton:
            return
        self._origin = self._to_image_pos(event.position().toPoint())
        self._current = self._origin
        self.update()

    def mouseMoveEvent(self, event):
        if self._origin is None:
            return
        self._current = self._to_image_pos(event.position().toPoint())
        self.update()

    def mouseReleaseEvent(self, event):
        if self._origin is None:
            return
        self._current = self._to_image_pos(event.position().toPoint())
        self._emit_selection()
        self.update()

    def _emit_selection(self):
        if self._origin is None or self._current is None:
            self.selection_changed.emit(None)
            return
        x1, y1 = self._origin
        x2, y2 = self._current
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        if x2 - x1 < 4 or y2 - y1 < 4:
            self.selection_changed.emit(None)
            return
        self.selection_changed.emit((x1, y1, x2, y2))

    def paintEvent(self, event):
        # 不调用 super().paintEvent()：QLabel 只认 setPixmap 设进去的图，
        # 而这里是自己维护 _pixmap，所以整张画布手动绘制
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor("#202020"))
        if self._pixmap is not None and not self._pixmap.isNull():
            painter.drawPixmap(0, 0, self._pixmap)
        if self._origin is not None and self._current is not None and self._scale > 0:
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 60, 60), 2))
            s = self._scale
            x1, y1 = self._origin
            x2, y2 = self._current
            rect = QtCore.QRect(
                int(min(x1, x2) * s), int(min(y1, y2) * s),
                max(1, int(abs(x2 - x1) * s)), max(1, int(abs(y2 - y1) * s)))
            painter.drawRect(rect)
        painter.end()


class TemplateToolDialog(QtWidgets.QDialog):
    """素材工具对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("素材工具 - 截取模板图 / 匹配测试")
        self.resize(1000, 860)

        self._windows_opt = WindowsHandle()
        self._capture = WindowsCapture()
        self._hwnd_list: list = []
        self._frame: np.ndarray = None      # 最近一次窗口截图(BGRA)
        self._selection: tuple = None       # (x1, y1, x2, y2) 原图坐标

        # ---------------- 顶部：窗口选择 ----------------
        self._combo_hwnd = QtWidgets.QComboBox()
        self._combo_hwnd.setMinimumWidth(320)
        self._button_refresh = QtWidgets.QPushButton("刷新窗口")
        self._button_capture = QtWidgets.QPushButton("截取游戏画面")
        self._button_capture.setEnabled(False)

        self._combo_set = QtWidgets.QComboBox()
        self._combo_set.addItems(list(TEMPLATE_SETS.keys()))
        self._combo_set.setMinimumWidth(140)
        self._combo_set.setToolTip("选择要截取哪一套模板。切换后“保存为”里的清单会跟着换。")

        _lay_top = QtWidgets.QHBoxLayout()
        _lay_top.addWidget(QtWidgets.QLabel("模板集："))
        _lay_top.addWidget(self._combo_set)
        _lay_top.addWidget(QtWidgets.QLabel("游戏窗口："))
        _lay_top.addWidget(self._combo_hwnd)
        _lay_top.addWidget(self._button_refresh)
        _lay_top.addWidget(self._button_capture)
        _lay_top.addStretch(1)

        # ---------------- 中部：画布 ----------------
        self._canvas = ImageCanvas()
        _lay_canvas = QtWidgets.QHBoxLayout()
        _lay_canvas.addWidget(self._canvas)
        _lay_canvas.addStretch(1)

        self._label_selection = QtWidgets.QLabel("选区：请先截取画面，然后在图上按住鼠标左键拖拽框选")
        self._label_selection.setStyleSheet("color: #b00;")

        # ---------------- 下部：保存 ----------------
        self._combo_target = QtWidgets.QComboBox()
        self._reload_targets()
        self._combo_target.setMinimumWidth(420)

        self._line_custom = QtWidgets.QLineEdit()
        self._line_custom.setPlaceholderText("自定义文件名（可选，如 xxx.png）")
        self._line_custom.setMaximumWidth(220)

        self._button_save = QtWidgets.QPushButton("保存为模板")
        self._button_save.setEnabled(False)
        self._button_save.setStyleSheet("font-weight: bold;")

        _lay_save = QtWidgets.QHBoxLayout()
        _lay_save.addWidget(QtWidgets.QLabel("保存为："))
        _lay_save.addWidget(self._combo_target)
        _lay_save.addWidget(self._line_custom)
        _lay_save.addWidget(self._button_save)
        _lay_save.addStretch(1)

        # ---------------- 测试匹配 ----------------
        self._button_test = QtWidgets.QPushButton("测试所有模板的匹配度")
        self._button_test.setEnabled(False)
        self._text_result = QtWidgets.QPlainTextEdit()
        self._text_result.setReadOnly(True)
        self._text_result.setFixedHeight(180)
        self._text_result.setStyleSheet("font-family: Consolas, monospace;")

        self._label_tip = QtWidgets.QLabel(
            "使用步骤：\n"
            "1) 在游戏里把界面停在该素材出现的位置（例如停在“我的战斗”面板 / 打开背包停在酒名那一行）；\n"
            "2) 点“截取游戏画面”；\n"
            "3) 在画面上按住鼠标左键框选目标（只框文字/按钮本体，不要带多余的会变化的背景）；\n"
            "4) 选择要保存的模板 → 点“保存为模板”；\n"
            "5) 点“测试所有模板的匹配度”，匹配度 ≥ 0.85 才可以被识别；偏低就重新框选。\n"
            "说明：本工具与程序识别使用同一套截图接口，比微信/QQ截图更可靠。"
        )
        self._label_tip.setWordWrap(True)
        self._label_tip.setStyleSheet("color: #555;")

        # ---------------- 向导条（只有配了向导表的模板集才显示） ----------------
        self._button_prev = QtWidgets.QPushButton("◀ 上一步")
        self._button_next = QtWidgets.QPushButton("下一步 ▶")
        self._label_wizard = QtWidgets.QLabel("")
        self._label_wizard.setWordWrap(True)
        self._label_wizard.setStyleSheet("font-weight: bold; font-size: 13px; color: #004a99;")
        self._label_progress = QtWidgets.QLabel("")
        self._label_progress.setStyleSheet("color: #070;")
        self._button_checklist = QtWidgets.QPushButton("全部清单…")

        self._widget_wizard = QtWidgets.QWidget()
        _lay_wizard = QtWidgets.QHBoxLayout(self._widget_wizard)
        _lay_wizard.setContentsMargins(0, 0, 0, 0)
        _lay_wizard.addWidget(self._button_prev)
        _lay_wizard.addWidget(self._button_next)
        _lay_wizard.addWidget(self._label_wizard, 1)
        _lay_wizard.addWidget(self._label_progress)
        _lay_wizard.addWidget(self._button_checklist)

        _lay_main = QtWidgets.QVBoxLayout(self)
        _lay_main.addLayout(_lay_top)
        _lay_main.addWidget(self._widget_wizard)
        _lay_main.addLayout(_lay_canvas)
        _lay_main.addWidget(self._label_selection)
        _lay_main.addLayout(_lay_save)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addWidget(self._button_test)
        _lay_main.addWidget(self._text_result)

        self._button_refresh.clicked.connect(self.refresh_windows)
        self._button_capture.clicked.connect(self.capture_frame)
        self._button_save.clicked.connect(self.save_template)
        self._button_test.clicked.connect(self.test_match)
        self._canvas.selection_changed.connect(self._on_selection_changed)
        self._combo_set.currentTextChanged.connect(self._on_template_set_changed)
        self._button_prev.clicked.connect(lambda: self._wizard_step(-1))
        self._button_next.clicked.connect(lambda: self._wizard_step(1))
        self._button_checklist.clicked.connect(self._show_checklist)
        self._combo_target.currentIndexChanged.connect(self._update_wizard)

        self.refresh_windows()
        self._update_wizard()

    # ------------------------------------------------------------------ 窗口/截图

    def _current_set(self) -> dict:
        """当前选中的模板集"""
        return TEMPLATE_SETS.get(self._combo_set.currentText(), TEMPLATE_SETS[DEFAULT_TEMPLATE_SET])

    def _current_items(self) -> list:
        """当前模板集的 (文件名, 说明) 清单"""
        return self._current_set()["items"]

    def _reload_targets(self):
        """按当前模板集重建“保存为”下拉"""
        self._combo_target.clear()
        for filename, label in self._current_items():
            self._combo_target.addItem(f"{label}  ->  {filename}", filename)

    def _on_template_set_changed(self, _name: str):
        """切换模板集：清单跟着换，并把上一套的测试结果清掉，避免看成套的结论"""
        self._reload_targets()
        if hasattr(self, "_text_result"):
            self._text_result.clear()
        self._update_wizard()

    # ------------------------------------------------------------------ 截图向导

    def _guide(self) -> dict:
        """当前模板集的向导表；没有则返回 None"""
        return TEMPLATE_GUIDES.get(self._combo_set.currentText())

    def _refresh_progress(self):
        """统计当前模板集里已经存了几张"""
        if not hasattr(self, "_label_progress"):
            return
        items = self._current_items()
        save_dir = self._template_dir()
        done = sum(1 for fn, _ in items if os.path.exists(os.path.join(save_dir, fn)))
        self._label_progress.setText(f"已完成 {done}/{len(items)}")

    def _update_wizard(self, *_args):
        """把向导条与下方提示刷新成"当前这一步"的内容"""
        if not hasattr(self, "_widget_wizard"):
            return
        guide = self._guide()
        self._widget_wizard.setVisible(bool(guide))
        if not guide:
            return

        items = self._current_items()
        if not items:
            return
        idx = max(0, min(self._combo_target.currentIndex(), len(items) - 1))
        filename, label = items[idx]
        _title = label.split(" ", 1)[-1] if label[:1].isdigit() else label
        info = guide.get(filename)

        if info is None:
            self._label_wizard.setText(f"第 {idx + 1}/{len(items)} 步 —— {_title}")
            self._label_tip.setText("这一步没有专门说明，按常规框选：只框文字/按钮本体，"
                                    "越紧凑越准，不要带会变化的背景。")
        else:
            screen, need, size, detail = info
            self._label_wizard.setText(
                f"第 {idx + 1}/{len(items)} 步 · {LINGXIAO_SCREENS.get(screen, '')} —— {_title}")
            self._label_tip.setText(
                f"【框什么】{detail}\n"
                f"【参考尺寸】{size}\n"
                f"【是否必需】{'必需' if need else '可选，暂时截不到可以先跳过'}\n"
                f"【怎么存】截取游戏画面 → 在图上拖拽框选 → 点“保存为模板”（保存后自动进下一步）")
        self._refresh_progress()

    def _wizard_step(self, delta: int):
        """向导步进：delta = +1 下一步 / -1 上一步"""
        count = self._combo_target.count()
        if count == 0:
            return
        nxt = min(max(self._combo_target.currentIndex() + delta, 0), count - 1)
        self._combo_target.setCurrentIndex(nxt)
        self._update_wizard()

    def _show_checklist(self):
        """弹出完整清单，双击任意一项可直接跳过去"""
        items = self._current_items()
        save_dir = self._template_dir()
        guide = self._guide() or {}

        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("截图清单")
        dlg.resize(780, 580)

        lst = QtWidgets.QListWidget()
        for i, (filename, label) in enumerate(items):
            done = os.path.exists(os.path.join(save_dir, filename))
            info = guide.get(filename)
            mark = "必需" if (info and info[1]) else ("可选" if info else "")
            _title = label.split(" ", 1)[-1] if label[:1].isdigit() else label
            lst.addItem(f"{'✔' if done else '□'}  {i + 1:02d}  {_title}"
                        f"{('　[' + mark + ']') if mark else ''}")
        lst.setCurrentRow(max(0, self._combo_target.currentIndex()))

        def _jump():
            row = lst.currentRow()
            if row >= 0:
                self._combo_target.setCurrentIndex(row)
            dlg.accept()

        lst.itemDoubleClicked.connect(lambda _item: _jump())
        _btn = QtWidgets.QPushButton("跳到这一步")
        _btn.clicked.connect(_jump)

        _lay = QtWidgets.QVBoxLayout(dlg)
        _lay.addWidget(QtWidgets.QLabel("✔ = 已保存　□ = 还没截　　双击任意一项可直接跳过去"))
        _lay.addWidget(lst, 1)
        _lay.addWidget(_btn)
        dlg.exec()

    def _template_dir(self) -> str:
        return PathUtil().get_path_from_resources(self._current_set()["dir"])

    def refresh_windows(self):
        """刷新游戏窗口列表"""
        self._hwnd_list = self._windows_opt.get_windows_handle()
        self._combo_hwnd.clear()
        for index, hwnd in enumerate(self._hwnd_list):
            self._combo_hwnd.addItem(f"窗口{index + 1}  (hwnd={hwnd})", hwnd)
        has_window = len(self._hwnd_list) > 0
        self._button_capture.setEnabled(has_window)
        if not has_window:
            self._text_result.setPlainText("未找到游戏窗口。请先启动游戏并确认窗口没有被最小化。")

    def capture_frame(self):
        """截取所选窗口的画面"""
        hwnd = self._combo_hwnd.currentData()
        if hwnd is None:
            QtWidgets.QMessageBox.warning(self, "提示", "请先选择一个游戏窗口。")
            return
        # 先激活窗口，保证截到的是当前画面
        if not self._windows_opt.activate_windows(hwnd):
            QtWidgets.QMessageBox.warning(
                self, "提示",
                "无法把游戏窗口切到前台。\n请手动点一下游戏窗口，再回来点“截取游戏画面”。")
            return
        time.sleep(0.25)
        cap = self._capture.capture(hwnd)
        if cap is None:
            QtWidgets.QMessageBox.warning(
                self, "提示",
                "截图失败：请确认游戏窗口没有被最小化，并且已经显示在屏幕上。")
            return
        if self._capture.frame_is_blank(cap.pic_content):
            QtWidgets.QMessageBox.warning(
                self, "提示",
                "截到的画面是一片黑（游戏可能还在读条，或窗口被完全遮挡）。\n"
                "请把游戏画面显示出来后再截一次。")
            return

        self._frame = np.ascontiguousarray(cap.pic_content)  # BGRA
        h, w = self._frame.shape[:2]
        brightness = float(self._frame[::8, ::8, :3].mean())   # 抽样，别统计全图
        qimg = QtGui.QImage(self._frame.data, w, h, w * 4,
                            QtGui.QImage.Format.Format_ARGB32).copy()
        self._canvas.set_image(qimg)
        self._selection = None
        self._label_selection.setText(
            f"已截取画面 {w}x{h}（{self._capture.last_method or '未知方式'}，"
            f"平均亮度 {brightness:.0f}/255），请在图上拖拽框选目标区域")
        self._label_selection.setStyleSheet("color: #b00;")
        self._button_save.setEnabled(False)
        self._button_test.setEnabled(True)

    # ------------------------------------------------------------------ 选区

    def _on_selection_changed(self, selection):
        self._selection = selection
        if selection is None:
            self._label_selection.setText("未选中有效区域（请拖拽一个至少 4x4 的矩形）")
            self._label_selection.setStyleSheet("color: #b00;")
            self._button_save.setEnabled(False)
            return
        x1, y1, x2, y2 = selection
        self._label_selection.setText(
            f"选区：左上({x1}, {y1})  宽 {x2 - x1}  高 {y2 - y1}"
            f"    —— 建议只框文字/按钮本体，越紧凑越准")
        self._label_selection.setStyleSheet("color: #070;")
        self._button_save.setEnabled(True)

    # ------------------------------------------------------------------ 保存

    def save_template(self):
        """把框选区域保存为模板图"""
        if self._frame is None or self._selection is None:
            QtWidgets.QMessageBox.warning(self, "提示", "请先截取画面并框选区域。")
            return

        filename = self._line_custom.text().strip() or self._combo_target.currentData()
        if not filename.lower().endswith(".png"):
            filename += ".png"

        x1, y1, x2, y2 = self._selection
        # 只取 BGR 三通道：存成带 alpha 的四通道 PNG，读回来时很容易把
        # 通道顺序当错（cv2 存的是 RGBA，按 BGR 解释就 R/B 互换），匹配度会莫名偏低
        crop = self._frame[y1:y2, x1:x2, :3]
        if crop.size == 0:
            QtWidgets.QMessageBox.warning(self, "提示", "选区太小，请重新框选。")
            return

        save_dir = self._template_dir()
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, filename)
        try:
            ok, buf = cv2.imencode(".png", crop)
            if not ok:
                raise IOError("编码失败")
            buf.tofile(save_path)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "保存失败", f"写入失败：{exc}")
            return

        self._text_result.setPlainText(
            f"已保存：{save_path}\n尺寸：{crop.shape[1]}x{crop.shape[0]}\n\n"
            f"提示：如果该素材是④匹配弹窗图标，建议框选时带上一点周围背景，"
            f"比抠成透明图更容易匹配。")

        self._refresh_progress()
        # 用"保存为"清单存的，存完自动进下一步；填了自定义文件名的说明不是向导流程，不跳
        _custom_name = self._line_custom.text().strip()
        self._line_custom.clear()
        if not _custom_name:
            self._wizard_step(1)

    # ------------------------------------------------------------------ 匹配测试

    def test_match(self):
        """对当前截图逐个模板做匹配测试"""
        if self._frame is None:
            QtWidgets.QMessageBox.warning(self, "提示", "请先截取画面。")
            return

        save_dir = self._template_dir()
        lines: list = [f"当前截图尺寸：{self._frame.shape[1]}x{self._frame.shape[0]}",
                       f"判定阈值：{MATCH_THRESHOLD}", "-" * 66]

        for filename, label in self._current_items():
            path = os.path.join(save_dir, filename)
            tmpl = _load_template_rgb(path)
            if tmpl is None:
                lines.append(f"{label}\n    素材缺失：{filename}")
                continue
            try:
                res = find_all_template(im_source=self._frame, im_template=tmpl,
                                        threshold=0.2, max_cnt=1, to_gray=True)
            except Exception as exc:
                lines.append(f"{label}\n    匹配异常：{exc}")
                continue
            if not res:
                lines.append(f"{label}\n    完全未匹配　({filename} {tmpl.shape[1]}x{tmpl.shape[0]})")
                continue
            conf = res[0]["confidence"]
            cx, cy = res[0]["result"]
            if conf >= MATCH_THRESHOLD:
                flag = "可用"
            elif conf >= 0.7:
                flag = "偏低，建议重截"
            else:
                flag = "不匹配，必须重截"
            lines.append(f"{label}\n    匹配度 {conf:.3f} [{flag}]"
                         f"　位置 ({cx:.0f}, {cy:.0f})　({filename} {tmpl.shape[1]}x{tmpl.shape[0]})")

        lines.append("-" * 66)
        lines.append("注意：请让游戏停在该素材实际出现的界面再测试，否则结果无意义。")
        self._text_result.setPlainText("\n".join(lines))


if __name__ == "__main__":
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = TemplateToolDialog()
    w.show()
    app.exec()
