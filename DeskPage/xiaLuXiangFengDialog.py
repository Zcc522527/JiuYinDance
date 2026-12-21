from PySide6 import QtWidgets
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default

from DeskPage.settingDialogCommon import apply_spin_values, make_spin_box
from Utils.loadResources import (
    XIA_LU_XIANG_FENG_SPEED_PRESET,
    DEFAULT_XIA_LU_XIANG_FENG_SETTING,
    get_xia_lu_xiang_feng_setting,
    update_xia_lu_xiang_feng_setting,
)


class XiaLuXiangFengSetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """
    狭路相逢设置：打开面板的快捷键 + 速度档位
    """

    CUSTOM_PRESET = "自定义"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("狭路相逢设置")
        self.setFixedWidth(500)

        self._setting: dict = get_xia_lu_xiang_feng_setting()

        # 速度档位
        self._combo_preset = QtWidgets.QComboBox()
        self._combo_preset.addItems(list(XIA_LU_XIANG_FENG_SPEED_PRESET.keys()) + [self.CUSTOM_PRESET])

        # 每步操作延时
        self._spin_step_delay = self._make_spin_box(0.01, 3.00, 0.01, " 秒")
        # 点击前等待
        self._spin_click_before = self._make_spin_box(0.01, 1.00, 0.01, " 秒")
        # 点击后等待
        self._spin_click_after = self._make_spin_box(0.01, 1.00, 0.01, " 秒")

        self._label_tip = QtWidgets.QLabel(
            "档位越高越省时间：极速最快，稳健最不容易出错。\n"
            "匹配战斗后弹出图标的识别速度主要取决于‘每步操作延时’。\n"
            "修改保存后，下一次开始执行任务时生效，无需重启程序。\n"
            "若提示找不到入口/图标，请用「小工具-素材工具」重新截取模板图。"
        )
        self._label_tip.setWordWrap(True)

        _form = QtWidgets.QFormLayout()
        _form.addRow("速度档位：", self._combo_preset)
        _form.addRow("每步操作延时：", self._spin_step_delay)
        _form.addRow("点击前等待：", self._spin_click_before)
        _form.addRow("点击后等待：", self._spin_click_after)

        self._button_save = QtWidgets.QPushButton("保存")
        self._button_restore = QtWidgets.QPushButton("恢复默认")
        self._button_close = QtWidgets.QPushButton("关闭")

        _lay_button = QtWidgets.QHBoxLayout()
        _lay_button.addWidget(self._button_restore)
        _lay_button.addStretch(1)
        _lay_button.addWidget(self._button_save)
        _lay_button.addWidget(self._button_close)

        _lay_main = QtWidgets.QVBoxLayout(self)
        _lay_main.addLayout(_form)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addLayout(_lay_button)

        self._combo_preset.currentTextChanged.connect(self._on_preset_changed)
        for spin in (self._spin_step_delay, self._spin_click_before, self._spin_click_after):
            spin.valueChanged.connect(self._on_value_changed)
        self._button_save.clicked.connect(self.save_setting)
        self._button_restore.clicked.connect(self.restore_default)
        self._button_close.clicked.connect(self.close)

        self.load_setting()
        self._mark_saved()

    @staticmethod
    def _make_spin_box(min_value: float, max_value: float, step: float, suffix: str) -> QtWidgets.QDoubleSpinBox:
        return make_spin_box(min_value, max_value, step, suffix)

    def _apply_values(self, values: tuple):
        """
        将一组参数写入界面
        :param values: (每步延时, 点击前等待, 点击后等待)
        """
        apply_spin_values(
            (self._spin_step_delay, self._spin_click_before, self._spin_click_after),
            values,
        )

    def load_setting(self):
        """加载当前配置到界面"""
        preset: str = self._setting.get("preset", self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(True)
        if preset in XIA_LU_XIANG_FENG_SPEED_PRESET:
            self._combo_preset.setCurrentText(preset)
        else:
            self._combo_preset.setCurrentText(self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(False)
        self._apply_values((
            self._setting["step_delay"],
            self._setting["click_before_delay"],
            self._setting["click_after_delay"],
        ))

    def _on_preset_changed(self, preset: str):
        """切换档位时，自动填入该档位的推荐参数"""
        if preset in XIA_LU_XIANG_FENG_SPEED_PRESET:
            step_delay, click_before, click_after = XIA_LU_XIANG_FENG_SPEED_PRESET[preset]
            self._apply_values((step_delay, click_before, click_after))

    def _on_value_changed(self, _value: float):
        """手动调整参数时，档位自动切为‘自定义’"""
        if self._combo_preset.currentText() == self.CUSTOM_PRESET:
            return
        preset_values = XIA_LU_XIANG_FENG_SPEED_PRESET.get(self._combo_preset.currentText())
        current_values = (self._spin_step_delay.value(),
                          self._spin_click_before.value(),
                          self._spin_click_after.value())
        if preset_values is None or current_values != preset_values:
            self._combo_preset.blockSignals(True)
            self._combo_preset.setCurrentText(self.CUSTOM_PRESET)
            self._combo_preset.blockSignals(False)

    def _collect_setting(self) -> dict:
        """
        以当前配置为底再覆盖界面项，界面上没暴露的键不会被保存动作抹掉。
        """
        setting = dict(self._setting)
        setting.update({
            "preset": self._combo_preset.currentText(),
            "step_delay": round(self._spin_step_delay.value(), 3),
            "click_before_delay": round(self._spin_click_before.value(), 3),
            "click_after_delay": round(self._spin_click_after.value(), 3),
        })
        return setting

    def save_setting(self):
        """保存配置"""
        setting = self._collect_setting()
        if update_xia_lu_xiang_feng_setting(setting):
            self._setting = setting
            self._mark_saved()
            QtWidgets.QMessageBox.information(self, "提示", "狭路相逢配置已保存，下次开始执行任务时生效。")
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败，请检查程序目录是否可写入。")

    def restore_default(self):
        """恢复默认配置"""
        if not confirm_restore_default(self):
            return
        self._setting = dict(DEFAULT_XIA_LU_XIANG_FENG_SETTING)
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = XiaLuXiangFengSetting()
    w.show()
    app.exec()
