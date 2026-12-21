from PySide6.QtWidgets import QApplication, QWidget, QGridLayout, QCheckBox
from PySide6 import QtWidgets, QtCore
from PySide6.QtCore import Qt


"""
获取窗口
"""


class MonitorWindowsPage(QWidget):
    """一次获取窗口结果对应一个页面；复选框列表归实例所有，刷新不会残留旧控件。

    每行最多 4 个复选框自动换行，6 个以上窗口也不会把标签压成「窗口:」或撑大主窗口最小宽度。
    """
    selection_changed = QtCore.Signal()

    COLUMNS = 4

    def __init__(self, items: list):
        super().__init__()
        self.checkbox_list: list = []
        self.lay_out_windows_hwnd_list = QGridLayout(self)
        self.lay_out_windows_hwnd_list.setContentsMargins(0, 0, 0, 0)
        self.lay_out_windows_hwnd_list.setHorizontalSpacing(8)
        self.lay_out_windows_hwnd_list.setVerticalSpacing(2)
        self.update_checkboxes(items)

    def clear_checkboxes(self):
        for checkbox in self.checkbox_list:
            self.lay_out_windows_hwnd_list.removeWidget(checkbox)
            checkbox.setParent(None)
            checkbox.deleteLater()
        self.checkbox_list = []

    def update_checkboxes(self, items: list):
        self.clear_checkboxes()
        for item in items:
            checkbox = QCheckBox(str(item), self)
            checkbox.setChecked(True)  # 找到后，默认勾选起来
            checkbox.setMinimumWidth(checkbox.sizeHint().width())
            checkbox.toggled.connect(lambda _checked: self.selection_changed.emit())
            _index = len(self.checkbox_list)
            _row, _col = divmod(_index, self.COLUMNS)
            self.lay_out_windows_hwnd_list.addWidget(checkbox, _row, _col, Qt.AlignmentFlag.AlignCenter)
            self.checkbox_list.append(checkbox)

    def checked_items(self) -> list:
        return [checkbox.text() for checkbox in self.checkbox_list if checkbox.isChecked()]


class WindowsButton(QWidget):
    """
    获取窗口，测试窗口，开始执行
    """
    selection_changed = QtCore.Signal()

    def __init__(self):
        super().__init__()

        self.push_button_get_windows = QtWidgets.QPushButton("获取窗口", self)
        self.push_button_test_windows = QtWidgets.QPushButton("测试窗口", self)
        self.push_button_run_windows = QtWidgets.QPushButton("开始执行", self)
        self.push_button_run_windows.setObjectName("runButton")
        self.push_button_run_windows.setFixedHeight(40)
        self.push_button_test_windows.setFixedHeight(40)
        self.push_button_get_windows.setFixedHeight(40)
        self.push_button_test_windows.setToolTip("把游戏窗口切到前台并确认句柄有效")

        self._lay_out_windows_button = QtWidgets.QHBoxLayout()
        self._lay_out_windows_button.addWidget(self.push_button_get_windows)
        self._lay_out_windows_button.addWidget(self.push_button_test_windows)
        self._lay_out_windows_button.addWidget(self.push_button_run_windows)

        self.__tips_label_game_windows_is_None = QtWidgets.QLabel("未发现游戏窗口：请先打开游戏并进入经典模式")
        self.__tips_label_game_windows_is_None.setObjectName("hintLabel")
        self.__tips_label_game_windows_is_None.setWordWrap(False)

        self._monitor_page = None

        self._lay_out_button_check = QtWidgets.QVBoxLayout(self)
        self._lay_out_button_check.setSpacing(6)
        self._lay_out_button_check.setContentsMargins(0, 0, 0, 0)
        self._lay_out_button_check.addLayout(self._lay_out_windows_button)
        self._lay_out_button_check.addWidget(self.__tips_label_game_windows_is_None, alignment=Qt.AlignmentFlag.AlignCenter)

    def _remove_monitor_page(self):
        if self._monitor_page is not None:
            self._lay_out_button_check.removeWidget(self._monitor_page)
            self._monitor_page.setParent(None)
            self._monitor_page.deleteLater()
            self._monitor_page = None

    def get_windows(self, hwnd_list: list):
        """
        获取并渲染窗口数量（每次先移除旧页面，避免重复获取时复选框叠加）
        :return:
        """
        _game_windows: list[str] = list(hwnd_list)
        self._remove_monitor_page()
        if len(_game_windows) > 0:
            self._monitor_page = MonitorWindowsPage(_game_windows)
            self._monitor_page.selection_changed.connect(self.selection_changed.emit)
            self._lay_out_button_check.addWidget(self._monitor_page)
            self.__tips_label_game_windows_is_None.hide()
        else:
            self.__tips_label_game_windows_is_None.show()

    def get_windows_checked(self):
        """
        看看已经选择了哪些游戏窗口的句柄（只读当前页面的复选框）
        :return:
        """
        if self._monitor_page is None:
            return []
        return self._monitor_page.checked_items()


if __name__ == "__main__":
    app = QApplication([])
    window = WindowsButton()
    window.show()
    app.exec()
