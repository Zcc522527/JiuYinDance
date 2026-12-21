from PySide6 import QtWidgets
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default

from DeskPage.settingDialogCommon import make_int_spin, make_spin_box
from Utils.loadResources import (
    DEFAULT_AUTO_SKILL_SETTING,
    get_auto_skill_setting,
    update_auto_skill_setting,
)


class AutoSkillSetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """
    自动释放技能设置：技能按键序列 + 切换目标键 + 回到启动坐标
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("自动技能设置")
        self.setFixedWidth(560)

        self._setting: dict = get_auto_skill_setting()

        # 技能按键序列(逗号分隔)
        self._line_skill_keys = QtWidgets.QLineEdit()
        self._line_skill_keys.setToolTip("按顺序循环释放，用英文逗号分隔，例如：1,2,3,F1")

        # 切换目标键
        self._line_tab_key = QtWidgets.QLineEdit()
        self._line_tab_key.setMaxLength(12)
        self._line_tab_key.setToolTip("切换目标的按键，默认 Tab；也可用 F2 等自定义选怪键")

        self._check_use_tab = QtWidgets.QCheckBox("启用切换目标")
        self._spin_tab_every = self._make_int_spin(1, 999, " 轮", 1)

        self._check_return_origin = QtWidgets.QCheckBox("回到启动时的鼠标坐标")
        self._spin_return_every = self._make_int_spin(1, 999, " 轮", 1)
        self._check_click_origin = QtWidgets.QCheckBox("回到坐标后左键点击一下(选中目标)")
        self._check_click_before = QtWidgets.QCheckBox("每轮技能开始前左键点击一下目标")

        self._spin_skill_interval = self._make_double_spin(0.0, 30.0, 0.05, " 秒")
        self._spin_round_interval = self._make_double_spin(0.0, 60.0, 0.05, " 秒")
        self._spin_key_hold = self._make_double_spin(0.0, 3.0, 0.01, " 秒")
        self._spin_start_delay = self._make_double_spin(0.0, 60.0, 1.0, " 秒")
        self._spin_max_rounds = self._make_int_spin(0, 99999, " 轮", 1)

        self._label_tip = QtWidgets.QLabel(
            "使用说明：\n"
            "• 技能按键按顺序循环释放，例如 1,2,3 表示依次按 1、2、3\n"
            "• 开始任务后会先等待几秒，请把鼠标移到要打的目标位置，程序记录该坐标为“启动坐标”\n"
            "• 勾选“回到启动坐标”后，每轮会先把鼠标移回该位置，避免人物/镜头漂移后打空\n"
            "• 切换目标：按设定轮数自动按 Tab（或自定义选怪键）换下一个目标\n"
            "• 保存后下一次开始任务时生效，无需重启程序"
        )
        self._label_tip.setWordWrap(True)

        _form = QtWidgets.QFormLayout()
        _form.addRow("技能按键序列：", self._line_skill_keys)
        _form.addRow("技能间隔：", self._spin_skill_interval)
        _form.addRow("按键按住时长：", self._spin_key_hold)
        _form.addRow("每轮结束后等待：", self._spin_round_interval)
        _form.addRow("启动后延迟：", self._spin_start_delay)
        _form.addRow("最多执行轮数(0=不限)：", self._spin_max_rounds)

        _lay_tab = QtWidgets.QHBoxLayout()
        _lay_tab.addWidget(self._check_use_tab)
        _lay_tab.addWidget(QtWidgets.QLabel("切换目标键："))
        _lay_tab.addWidget(self._line_tab_key)
        _lay_tab.addWidget(QtWidgets.QLabel("每"))
        _lay_tab.addWidget(self._spin_tab_every)

        _lay_return = QtWidgets.QHBoxLayout()
        _lay_return.addWidget(self._check_return_origin)
        _lay_return.addWidget(QtWidgets.QLabel("每"))
        _lay_return.addWidget(self._spin_return_every)
        _lay_return.addWidget(QtWidgets.QLabel("轮回一次"))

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
        _lay_main.addLayout(_lay_tab)
        _lay_main.addLayout(_lay_return)
        _lay_main.addWidget(self._check_click_origin)
        _lay_main.addWidget(self._check_click_before)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addLayout(_lay_button)

        self._check_use_tab.toggled.connect(self._on_use_tab_changed)
        self._check_return_origin.toggled.connect(self._on_return_changed)
        self._button_save.clicked.connect(self.save_setting)
        self._button_restore.clicked.connect(self.restore_default)
        self._button_close.clicked.connect(self.close)

        self.load_setting()
        self._mark_saved()

    @staticmethod
    def _make_double_spin(min_value: float, max_value: float, step: float, suffix: str) -> QtWidgets.QDoubleSpinBox:
        return make_spin_box(min_value, max_value, step, suffix)

    @staticmethod
    def _make_int_spin(min_value: int, max_value: int, suffix: str, step: int) -> QtWidgets.QSpinBox:
        return make_int_spin(min_value, max_value, step, suffix)

    def _on_use_tab_changed(self, checked: bool):
        self._line_tab_key.setEnabled(checked)
        self._spin_tab_every.setEnabled(checked)

    def _on_return_changed(self, checked: bool):
        self._spin_return_every.setEnabled(checked)

    def load_setting(self):
        """加载当前配置到界面"""
        self._line_skill_keys.setText(",".join(self._setting.get("skill_keys", [])))
        self._line_tab_key.setText(str(self._setting.get("tab_key", "Tab")))
        self._spin_skill_interval.setValue(float(self._setting.get("skill_interval", 0.60)))
        self._spin_key_hold.setValue(float(self._setting.get("key_hold", 0.05)))
        self._spin_round_interval.setValue(float(self._setting.get("round_interval", 1.00)))
        self._spin_start_delay.setValue(float(self._setting.get("start_delay", 5.0)))
        self._spin_max_rounds.setValue(int(self._setting.get("max_rounds", 0)))
        self._spin_tab_every.setValue(int(self._setting.get("tab_every_rounds", 3)))
        self._spin_return_every.setValue(int(self._setting.get("return_every_rounds", 1)))
        self._check_use_tab.setChecked(bool(self._setting.get("use_tab", True)))
        self._check_return_origin.setChecked(bool(self._setting.get("return_origin", True)))
        self._check_click_origin.setChecked(bool(self._setting.get("click_origin", False)))
        self._check_click_before.setChecked(bool(self._setting.get("click_before_target", False)))
        self._on_use_tab_changed(self._check_use_tab.isChecked())
        self._on_return_changed(self._check_return_origin.isChecked())

    def _collect_setting(self) -> dict:
        keys_text: str = self._line_skill_keys.text().replace("，", ",")
        skill_keys = [k.strip() for k in keys_text.split(",") if k.strip()]
        return {
            "skill_keys": skill_keys,
            "skill_interval": round(self._spin_skill_interval.value(), 3),
            "key_hold": round(self._spin_key_hold.value(), 3),
            "round_interval": round(self._spin_round_interval.value(), 3),
            "start_delay": round(self._spin_start_delay.value(), 3),
            "max_rounds": int(self._spin_max_rounds.value()),
            "use_tab": self._check_use_tab.isChecked(),
            "tab_key": self._line_tab_key.text().strip() or "Tab",
            "tab_every_rounds": int(self._spin_tab_every.value()),
            "return_origin": self._check_return_origin.isChecked(),
            "return_every_rounds": int(self._spin_return_every.value()),
            "click_origin": self._check_click_origin.isChecked(),
            "click_before_target": self._check_click_before.isChecked(),
        }

    def save_setting(self):
        """保存配置"""
        setting = self._collect_setting()
        if not setting["skill_keys"]:
            QtWidgets.QMessageBox.warning(self, "提示", "请至少填写一个技能按键。")
            return
        if update_auto_skill_setting(setting):
            self._setting = setting
            self._mark_saved()
            QtWidgets.QMessageBox.information(self, "提示", "自动技能配置已保存，下次开始任务时生效。")
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败，请检查程序目录是否可写入。")

    def restore_default(self):
        """恢复默认配置"""
        if not confirm_restore_default(self):
            return
        self._setting = dict(DEFAULT_AUTO_SKILL_SETTING)
        self._setting["skill_keys"] = list(DEFAULT_AUTO_SKILL_SETTING["skill_keys"])
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = AutoSkillSetting()
    w.show()
    app.exec()
