import sys

from PySide6.QtWidgets import QApplication

from DeskPage.fuctionPage import TaskFunc
from DeskPage.menuPage import MenuUI
from DeskPage.statusBar import StatusBarProcess
from DeskPage.windowsMonitorPage import WindowsButton
from PySide6 import QtWidgets, QtCore, QtGui
from Utils.version import APP_NAME, APP_VERSION

APP_STYLE = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 9.5pt; }
QMainWindow, QDialog { background: #f5f6f8; }
QTabWidget::pane { border: 1px solid #d5d9e0; border-radius: 4px; background: #ffffff; }
QTabBar::tab { padding: 5px 10px; margin-right: 2px; border: 1px solid #d5d9e0;
               border-bottom: none; border-top-left-radius: 4px; border-top-right-radius: 4px;
               background: #e9ecf1; color: #444; }
QTabBar::tab:selected { background: #ffffff; color: #1f4e9a; font-weight: bold; }
QPushButton { min-height: 26px; padding: 4px 10px; border: 1px solid #b9c0cb;
              border-radius: 4px; background: #ffffff; color: #222; }
QPushButton:hover { background: #eef3fb; border-color: #7da2d6; }
QPushButton:disabled { color: #9aa1ab; background: #f0f1f3; border-color: #d8dbe0; }
QPushButton#inlineSettingButton { min-height: 18px; max-height: 18px; padding: 1px 4px; font-size: 9pt; }
QPushButton#runButton { background: #1f6feb; border-color: #1f6feb; color: #ffffff; font-weight: bold; }
QPushButton#runButton:hover { background: #1a5fd0; }
QPushButton#runButton:disabled { background: #c6cedb; border-color: #c6cedb; color: #f4f6f9; }
QPushButton#stopButton { background: #c0392b; border-color: #c0392b; color: #ffffff; font-weight: bold; }
QPushButton#stopButton:hover { background: #a93226; }
QRadioButton { min-height: 20px; spacing: 4px; }
QLabel#hintLabel { color: #5b6470; font-size: 8.5pt; }
QLabel#brandLabel { font-size: 12pt; font-weight: bold; color: #1f4e9a; }
QTextBrowser { background: #ffffff; border: 1px solid #d5d9e0; border-radius: 4px; }
"""


class MainUI(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()

        self.setMinimumSize(340, 600)
        self.resize(360, 660)
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")

        self.setWindowIcon(QtGui.QIcon("./_internal/Resources/logo/logo.ico"))

        self.__print_logs = QtWidgets.QTextBrowser()
        self.__print_logs.setMinimumHeight(180)
        self.__print_logs.setOpenExternalLinks(True)

        self.task_tab_windows = TaskFunc()

        self.windows_get = WindowsButton()

        _main_widget = QtWidgets.QWidget(self)
        _main_widget.setObjectName("mainCentral")
        self.setCentralWidget(_main_widget)

        _lay_out_header = QtWidgets.QHBoxLayout()
        _brand_label = QtWidgets.QLabel(APP_NAME)
        _brand_label.setObjectName("brandLabel")
        _version_label = QtWidgets.QLabel(f"v{APP_VERSION}")
        _version_label.setObjectName("hintLabel")
        _lay_out_header.addWidget(_brand_label)
        _lay_out_header.addWidget(_version_label)
        _lay_out_header.addStretch(1)

        _hint_label = QtWidgets.QLabel("① 选任务　② 勾窗口　③ 开始执行（鼠标中键可停）")
        _hint_label.setObjectName("hintLabel")
        _hint_label.setWordWrap(True)

        _lay_out_main = QtWidgets.QVBoxLayout(_main_widget)
        _lay_out_main.setSpacing(8)
        _lay_out_main.addLayout(_lay_out_header)
        _lay_out_main.addWidget(_hint_label)
        _lay_out_main.addWidget(self.task_tab_windows, 3)
        _lay_out_main.addWidget(self.windows_get)
        _lay_out_main.addWidget(self.__print_logs, 2)

        _lay_out_main.setContentsMargins(12, 10, 12, 10)

        # 让任务栏的高度大一些，不然任务放不下
        self.task_tab_windows.setMinimumHeight(200)  # 示例值，可根据需要调整

        self.status_bar = StatusBarProcess()
        self.setStatusBar(self.status_bar)

        # 顶部菜单栏
        menu_bar = MenuUI()
        self.setMenuBar(menu_bar)

        self.setStyleSheet(APP_STYLE)

    def log_print(self, text: str):
        """
        日志打印（同时写入日志文件，方便排查问题）
        :param text:
        :return:
        """
        __time: str = QtCore.QTime.currentTime().toString('HH:mm:ss')
        self.__print_logs.append(f"{__time} : {text}")
        try:
            from Utils.runLogger import write_log
            write_log(text)
        except Exception:
            pass

    def log_clear(self):
        """
        清理日志
        :return:
        """
        self.__print_logs.clear()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    w = MainUI()
    w.show()
    app.exec()
