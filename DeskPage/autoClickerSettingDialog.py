from PySide6 import QtWidgets
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default

from Utils.loadResources import (
    DEFAULT_AUTO_CLICKER_SETTING,
    get_auto_clicker_setting,
    update_auto_clicker_setting,
)


class AutoClickerSetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """
    鼠标连点设置：触发键 + 点击键 + 频率
    """

    BUTTON_CN = {"左键": "left", "右键": "right", "中键": "middle"}
    CN_BUTTON = {v: k for k, v in BUTTON_CN.items()}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("鼠标连点设置")
        self.setFixedWidth(540)

        self._setting: dict = get_auto_clicker_setting()

        # 触发模式
        self._combo_mode = QtWidgets.QComboBox()
        self._combo_mode.addItem("全自动连点（不需要触发键）", "auto")
        self._combo_mode.addItem("按住连点（按住触发键，松开即停）", "hold")
        self._combo_mode.addItem("切换连点（按一下开始，再按一下停止）", "toggle")
        self._combo_mode.setToolTip(
            "全自动：点开始执行就一直连点，按「停止执行」或鼠标中键结束。\n"
            "不需要按任何触发键，按 WASD 走路完全不受影响。\n"
            "按住/切换：需要一个触发键（鼠标键或键盘键），且不能和连点键相同。"
        )

        # 触发方式
        self._radio_mouse = QtWidgets.QRadioButton("鼠标键触发")
        self._radio_keyboard = QtWidgets.QRadioButton("键盘键触发")
        self._group_trigger = QtWidgets.QButtonGroup(self)
        self._group_trigger.addButton(self._radio_mouse)
        self._group_trigger.addButton(self._radio_keyboard)

        # 触发用的鼠标键
        self._combo_trigger_button = QtWidgets.QComboBox()
        self._combo_trigger_button.addItems(list(self.BUTTON_CN.keys()))

        # 触发用的键盘键
        self._line_trigger_key = QtWidgets.QLineEdit()
        self._line_trigger_key.setMaxLength(12)
        self._line_trigger_key.setToolTip("支持 F1-F12、字母、数字，例如 F8、Q、1")

        # 连点的鼠标键
        self._combo_click_button = QtWidgets.QComboBox()
        self._combo_click_button.addItems(list(self.BUTTON_CN.keys()))

        # 频率
        self._spin_frequency = QtWidgets.QDoubleSpinBox()
        self._spin_frequency.setRange(1, 30)
        self._spin_frequency.setSingleStep(1)
        self._spin_frequency.setDecimals(0)
        self._spin_frequency.setSuffix(" 次/秒")

        self._spin_click_hold = QtWidgets.QDoubleSpinBox()
        self._spin_click_hold.setRange(0, 1)
        self._spin_click_hold.setSingleStep(0.01)
        self._spin_click_hold.setDecimals(2)
        self._spin_click_hold.setSuffix(" 秒")

        self._spin_max_duration = QtWidgets.QDoubleSpinBox()
        self._spin_max_duration.setRange(0, 600)
        self._spin_max_duration.setSingleStep(0.5)
        self._spin_max_duration.setDecimals(1)
        self._spin_max_duration.setSuffix(" 秒")

        self._spin_total_limit = QtWidgets.QSpinBox()
        self._spin_total_limit.setRange(0, 9999999)
        self._spin_total_limit.setSingleStep(100)
        self._spin_total_limit.setSuffix(" 次")

        self._spin_start_delay = QtWidgets.QDoubleSpinBox()
        self._spin_start_delay.setRange(0, 60)
        self._spin_start_delay.setSingleStep(1)
        self._spin_start_delay.setDecimals(0)
        self._spin_start_delay.setSuffix(" 秒")

        self._label_tip = QtWidgets.QLabel(
            "使用说明：\n"
            "• 全自动：不需要任何触发键，点「开始执行」后一直连点，按「停止执行」或\n"
            "  鼠标中键结束；按 WASD 走路完全不影响连点（推荐）\n"
            "• 按住模式：按住触发键期间连点，松开立即停止\n"
            "• 切换模式：按一下开始持续连点，再按一下停止\n"
            "• 按住/切换需要一个触发键，且触发键不能和连点键相同——\n"
            "  否则连点注入的点击会把自己关掉。触发键建议用鼠标右键/中键或键盘键\n"
            "• 点击通过幽灵键鼠驱动发送，游戏可正常接收；WASD 等键盘操作不受影响\n"
            "• 连点时长上限、总次数上限都是安全保护，填 0 表示不限制\n"
            "• 保存后下一次开始任务时生效，无需重启程序"
        )
        self._label_tip.setWordWrap(True)

        _lay_trigger = QtWidgets.QHBoxLayout()
        _lay_trigger.addWidget(self._radio_mouse)
        _lay_trigger.addWidget(self._combo_trigger_button)
        _lay_trigger.addWidget(self._radio_keyboard)
        _lay_trigger.addWidget(self._line_trigger_key)

        _form = QtWidgets.QFormLayout()
        _form.addRow("触发模式：", self._combo_mode)
        _form.addRow("触发方式：", _lay_trigger)
        _form.addRow("连点鼠标键：", self._combo_click_button)
        _form.addRow("连点频率：", self._spin_frequency)
        _form.addRow("每次按下保持时长：", self._spin_click_hold)
        _form.addRow("单次连点时长上限(0=不限)：", self._spin_max_duration)
        _form.addRow("本次任务总次数上限(0=不限)：", self._spin_total_limit)
        _form.addRow("启动后延迟：", self._spin_start_delay)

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

        self._radio_mouse.toggled.connect(self._on_trigger_type_changed)
        self._combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        self._button_save.clicked.connect(self.save_setting)
        self._button_restore.clicked.connect(self.restore_default)
        self._button_close.clicked.connect(self.close)

        self.load_setting()
        self._mark_saved()

    def _on_mode_changed(self, _index=None):
        """
        全自动模式不需要触发键，把「触发方式」整排禁用，免得用户以为还要设置
        """
        is_auto = self._combo_mode.currentData() == "auto"
        for widget in (self._radio_mouse, self._radio_keyboard,
                       self._combo_trigger_button, self._line_trigger_key):
            widget.setEnabled(not is_auto)
        if not is_auto:
            self._on_trigger_type_changed(self._radio_mouse.isChecked())

    def _on_trigger_type_changed(self, checked: bool):
        self._combo_trigger_button.setEnabled(checked)
        self._line_trigger_key.setEnabled(not checked)

    def load_setting(self):
        """加载当前配置到界面"""
        mode: str = self._setting.get("mode", "hold")
        idx = self._combo_mode.findData(mode if mode in ("hold", "toggle", "auto") else "hold")
        self._combo_mode.setCurrentIndex(max(idx, 0))
        is_mouse: bool = self._setting.get("trigger_type", "mouse") == "mouse"
        self._radio_mouse.setChecked(is_mouse)
        self._radio_keyboard.setChecked(not is_mouse)
        self._combo_trigger_button.setCurrentText(
            self.CN_BUTTON.get(self._setting.get("trigger_button", "left"), "左键"))
        self._combo_click_button.setCurrentText(
            self.CN_BUTTON.get(self._setting.get("click_button", "left"), "左键"))
        self._line_trigger_key.setText(str(self._setting.get("trigger_key", "F8")))
        self._spin_frequency.setValue(float(self._setting.get("frequency", 10.0)))
        self._spin_click_hold.setValue(float(self._setting.get("click_hold", 0.05)))
        self._spin_max_duration.setValue(float(self._setting.get("max_duration", 0.0)))
        self._spin_total_limit.setValue(int(self._setting.get("total_limit", 0)))
        self._spin_start_delay.setValue(float(self._setting.get("start_delay", 3.0)))
        self._on_mode_changed()

    def _collect_setting(self) -> dict:
        """
        以当前配置为底再覆盖界面项，界面上没暴露的键不会被保存动作抹掉。
        """
        setting = dict(self._setting)
        setting.update({
            "mode": self._combo_mode.currentData() or "hold",
            "trigger_type": "mouse" if self._radio_mouse.isChecked() else "keyboard",
            "trigger_button": self.BUTTON_CN.get(self._combo_trigger_button.currentText(), "left"),
            "trigger_key": self._line_trigger_key.text().strip() or "F8",
            "click_button": self.BUTTON_CN.get(self._combo_click_button.currentText(), "left"),
            "frequency": round(self._spin_frequency.value(), 2),
            "click_hold": round(self._spin_click_hold.value(), 3),
            "max_duration": round(self._spin_max_duration.value(), 2),
            "total_limit": int(self._spin_total_limit.value()),
            "start_delay": round(self._spin_start_delay.value(), 2),
        })
        return setting

    def _autofix(self, setting: dict) -> tuple:
        """
        修正不合法的组合，返回 (修正后的配置, 给用户的提示)。

        这里**不拦保存**。之前是直接拒绝保存，用户点完只看到一个警告框，
        配置实际没变——下次开任务还是老配置，表现就是"设了触发键却完全没反应"。

        切换模式下触发键不能等于连点键（连点注入的点击会被当成"再按一下"），
        那就自动把触发方式改成键盘触发，让保存一定成功且可预期。
        """
        hint: str = ""
        if (setting["mode"] == "hold"
                and setting["trigger_type"] == "mouse"
                and setting["trigger_button"] == setting["click_button"]):
            setting = dict(setting)
            setting["mode"] = "auto"
            _cn = self.CN_BUTTON.get(setting["click_button"], setting["click_button"])
            hint = (f"\n\n已自动把触发模式改为「全自动连点」。\n"
                    f"原因：按住模式下触发键不能和连点键相同（都是{_cn}），"
                    f"否则连点注入的点击会把自己关掉。\n"
                    f"全自动模式不需要触发键，点开始后一直连点，按停止或鼠标中键结束。")
        elif (setting["mode"] == "toggle"
                and setting["trigger_type"] == "mouse"
                and setting["trigger_button"] == setting["click_button"]):
            setting = dict(setting)
            setting["trigger_type"] = "keyboard"
            if not setting.get("trigger_key"):
                setting["trigger_key"] = "F8"
            _cn = self.CN_BUTTON.get(setting["click_button"], setting["click_button"])
            hint = (f"\n\n已自动把触发方式改为「键盘键触发」，触发键 {setting['trigger_key']}。\n"
                    f"原因：切换模式下触发键不能和连点键相同（都是{_cn}），"
                    f"否则连点会把自己关掉。\n"
                    f"如果不想要键盘键，把触发模式改成「全自动连点」即可，完全不需要触发键。")
        return setting, hint

    def save_setting(self):
        """保存配置"""
        setting, hint = self._autofix(self._collect_setting())
        if update_auto_clicker_setting(setting):
            self._setting = setting
            self._mark_saved()
            # 界面同步成实际保存的值，免得看到的和存进去的不一致
            self.load_setting()
            QtWidgets.QMessageBox.information(self, "提示",
                                             "鼠标连点配置已保存，下次开始任务时生效。" + hint)
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败，请检查程序目录是否可写入。")

    def restore_default(self):
        """恢复默认配置"""
        if not confirm_restore_default(self):
            return
        self._setting = dict(DEFAULT_AUTO_CLICKER_SETTING)
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = AutoClickerSetting()
    w.show()
    app.exec()
