"""设置对话框通用安全行为：中文按钮确认框、恢复默认确认、未保存修改关闭确认。"""

from PySide6 import QtWidgets


def _message_box(parent, title: str, text: str, icon) -> QtWidgets.QMessageBox:
    box = QtWidgets.QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(icon)
    box.setText(text)
    return box


def ask_yes_no(parent, title: str, text: str, yes_text: str = "确定",
               no_text: str = "取消", default_yes: bool = False) -> bool:
    """中文按钮的确认框；默认落在「取消」一侧，回车不会误改数据。"""
    box = _message_box(parent, title, text, QtWidgets.QMessageBox.Icon.Question)
    yes_btn = box.addButton(yes_text, QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    no_btn = box.addButton(no_text, QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(yes_btn if default_yes else no_btn)
    box.setEscapeButton(no_btn)
    box.exec()
    return box.clickedButton() is yes_btn


def info(parent, title: str, text: str):
    """中文按钮的提示框（「知道了」），替代系统默认的英文 OK。"""
    box = _message_box(parent, title, text, QtWidgets.QMessageBox.Icon.Information)
    ok_btn = box.addButton("知道了", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(ok_btn)
    box.setEscapeButton(ok_btn)
    box.exec()


def warn(parent, title: str, text: str):
    """中文按钮的警告框（「知道了」）。"""
    box = _message_box(parent, title, text, QtWidgets.QMessageBox.Icon.Warning)
    ok_btn = box.addButton("知道了", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(ok_btn)
    box.setEscapeButton(ok_btn)
    box.exec()


def confirm(parent, title: str, text: str, yes_text: str = "确定") -> bool:
    """默认「取消」的确认框，避免回车/误触直接改数据。"""
    return ask_yes_no(parent, title, text, yes_text=yes_text, no_text="取消", default_yes=False)


def confirm_restore_default(parent) -> bool:
    """「恢复默认」会把全部参数写回文件，先让用户确认。"""
    return confirm(parent, "恢复默认",
                   "将把全部参数还原为默认值并立即保存，是否继续？")


class UnsavedGuardMixin:
    """混入 QDialog 子类（放在 QDialog 前面）：关闭/取消前若有未保存修改先确认。

    子类需要实现 `_collect_setting()`，并在初始化完成与每次保存成功后调用
    `_mark_saved()`。测试脚本直接实例化对话框不触发关闭，不受影响。
    """

    def _mark_saved(self):
        try:
            self._saved_snapshot = dict(self._collect_setting())
        except Exception:
            self._saved_snapshot = None
        self._allow_close = False

    def _has_unsaved(self) -> bool:
        snapshot = getattr(self, "_saved_snapshot", None)
        if snapshot is None:
            return False
        try:
            return dict(self._collect_setting()) != snapshot
        except Exception:
            return False

    def _confirm_discard(self) -> bool:
        if getattr(self, "_allow_close", False):
            return True
        if not self._has_unsaved():
            self._allow_close = True
            return True
        if confirm(self, "未保存的修改", "当前有尚未保存的修改，确定放弃并关闭？"):
            self._allow_close = True
            return True
        return False

    def showEvent(self, event):
        self._allow_close = False
        super().showEvent(event)

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
            super().closeEvent(event)
        else:
            event.ignore()

    def reject(self):
        if self._confirm_discard():
            super().reject()
