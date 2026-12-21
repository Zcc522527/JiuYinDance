from PySide6 import QtWidgets, QtCore
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default

from DeskPage.settingDialogCommon import apply_spin_values, make_spin_box
from Utils.loadResources import (
    LUCKY_MONEY_SPEED_PRESET,
    DEFAULT_LUCKY_MONEY_SETTING,
    get_lucky_money_setting,
    update_lucky_money_setting,
)


class LuckyMoneySpeedSetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """
    幸运币兑换速度设置
    """

    CUSTOM_PRESET = "自定义"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("兑换速度设置")
        self.setFixedWidth(500)

        self._setting: dict = get_lucky_money_setting()

        # 速度档位
        self._combo_preset = QtWidgets.QComboBox()
        self._combo_preset.addItems(list(LUCKY_MONEY_SPEED_PRESET.keys()) + [self.CUSTOM_PRESET])

        # 每步操作延时
        self._spin_step_delay = self._make_spin_box(0.01, 3.00, 0.01, " 秒")
        # 点击后等待
        self._spin_click_after = self._make_spin_box(0.01, 3.00, 0.01, " 秒")
        # 兑换成功后等待
        self._spin_result_delay = self._make_spin_box(0.01, 5.00, 0.01, " 秒")

        # 精简步骤 / 加速开关
        self._check_skip_result = QtWidgets.QCheckBox("跳过“可获得的幸运硬币”步骤（少一次识别+点击，推荐）")
        self._check_skip_result.setToolTip(
            "这一步只是预览兑换结果，跳过它不影响兑换本身。\n"
            "如果实测发现跳过之后兑换不成功，取消勾选即可恢复。"
        )
        self._check_fast_mode = QtWidgets.QCheckBox("复用坐标加速：识别一次后只点不找（推荐，快很多）")
        self._check_fast_mode.setToolTip(
            "第一轮正常识别各元素位置并记住坐标，之后每轮只截一次图校验界面没变，\n"
            "然后按坐标直接连点，省掉每轮多次截图查找。\n"
            "界面没变时极快；若界面变化会自动回退到重新识别，也可取消勾选关闭该功能。"
        )
        self._check_instant_move = QtWidgets.QCheckBox("鼠标瞬移：直接把指针定位到目标（推荐）")
        self._check_instant_move.setToolTip(
            "取消勾选后鼠标会走拟人轨迹，慢一点但更稳。\n"
            "如果实测发现偶尔点偏、点空，取消勾选即可。"
        )

        self._label_tip = QtWidgets.QLabel(
            "档位越高越省时间:狂暴最快,稳健最不容易出错。\n"
            "本版本已把鼠标移动、按下释放的驱动延时压到最低,档位主要控制“两次点击之间等多久”。\n"
            "如果日志出现“未找到xx”提示,说明速度过快,请调低一档。\n"
            "修改保存后,下一次开始执行任务即生效,无需重启程序。"
        )
        self._label_tip.setWordWrap(True)

        _form = QtWidgets.QFormLayout()
        _form.addRow("速度档位：", self._combo_preset)
        _form.addRow("每步操作延时：", self._spin_step_delay)
        _form.addRow("点击后等待：", self._spin_click_after)
        _form.addRow("兑换成功后等待：", self._spin_result_delay)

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
        _lay_main.addWidget(self._check_skip_result)
        _lay_main.addWidget(self._check_fast_mode)
        _lay_main.addWidget(self._check_instant_move)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addLayout(_lay_button)

        self._combo_preset.currentTextChanged.connect(self._on_preset_changed)
        for spin in (self._spin_step_delay, self._spin_click_after, self._spin_result_delay):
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
        :param values: (每步延时, 点击后等待, 兑换成功后等待)
        """
        apply_spin_values(
            (self._spin_step_delay, self._spin_click_after, self._spin_result_delay),
            values,
        )

    def load_setting(self):
        """
        加载当前配置到界面
        """
        preset: str = self._setting.get("preset", self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(True)
        if preset in LUCKY_MONEY_SPEED_PRESET:
            self._combo_preset.setCurrentText(preset)
        else:
            self._combo_preset.setCurrentText(self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(False)
        self._apply_values((
            self._setting["step_delay"],
            self._setting["click_after_delay"],
            self._setting["result_delay"],
        ))
        self._check_skip_result.setChecked(bool(self._setting.get("skip_result_step", True)))
        self._check_fast_mode.setChecked(bool(self._setting.get("fast_mode", True)))
        self._check_instant_move.setChecked(bool(self._setting.get("instant_move", True)))

    def _on_preset_changed(self, preset: str):
        """
        切换档位时,自动填入该档位的推荐参数
        """
        if preset in LUCKY_MONEY_SPEED_PRESET:
            step_delay, _before, click_after, result_delay = LUCKY_MONEY_SPEED_PRESET[preset]
            self._apply_values((step_delay, click_after, result_delay))

    def _on_value_changed(self, _value: float):
        """
        手动调整参数时,档位自动切为"自定义"
        """
        if self._combo_preset.currentText() == self.CUSTOM_PRESET:
            return
        preset_values = LUCKY_MONEY_SPEED_PRESET.get(self._combo_preset.currentText())
        current_values = (self._spin_step_delay.value(), self._spin_click_after.value(), self._spin_result_delay.value())
        if preset_values is None or current_values != (preset_values[0], preset_values[2], preset_values[3]):
            self._combo_preset.blockSignals(True)
            self._combo_preset.setCurrentText(self.CUSTOM_PRESET)
            self._combo_preset.blockSignals(False)

    def _collect_setting(self) -> dict:
        """
        收集界面上的配置。

        以当前配置为底再覆盖界面上的项：界面上没暴露的键（如以后新增的开关）
        不会被保存动作悄悄抹掉。原来是从零拼一个新 dict，手改过配置文件的人
        一点"保存"就丢设置。
        """
        setting = dict(self._setting)
        click_after: float = self._spin_click_after.value()
        setting.update({
            "preset": self._combo_preset.currentText(),
            "step_delay": round(self._spin_step_delay.value(), 3),
            "click_before_delay": round(min(click_after * 0.4, 0.2), 3),
            "click_after_delay": round(click_after, 3),
            "result_delay": round(self._spin_result_delay.value(), 3),
            "skip_result_step": self._check_skip_result.isChecked(),
            "fast_mode": self._check_fast_mode.isChecked(),
            "instant_move": self._check_instant_move.isChecked(),
        })
        return setting

    def save_setting(self):
        """
        保存配置
        """
        setting = self._collect_setting()
        if update_lucky_money_setting(setting):
            self._setting = setting
            self._mark_saved()
            QtWidgets.QMessageBox.information(self, "提示", "兑换速度已保存,下次开始执行任务时生效。")
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败,请检查程序目录是否可写入。")

    def restore_default(self):
        if not confirm_restore_default(self):
            return
        """
        恢复默认速度
        """
        self._setting = dict(DEFAULT_LUCKY_MONEY_SETTING)
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = LuckyMoneySpeedSetting()
    w.show()
    app.exec()
