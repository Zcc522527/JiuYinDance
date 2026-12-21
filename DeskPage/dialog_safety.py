"""设置对话框通用安全行为：恢复默认前确认、有未保存修改时关闭前确认。"""

from PySide6 import QtWidgets


def confirm(parent, title: str, text: str) -> bool:
    """默认「否」的确认框，避免回车/误触直接改数据。"""
    answer = QtWidgets.QMessageBox.question(
        parent, title, text,
        QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
        QtWidgets.QMessageBox.StandardButton.No,
    )
    return answer == QtWidgets.QMessageBox.StandardButton.Yes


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
