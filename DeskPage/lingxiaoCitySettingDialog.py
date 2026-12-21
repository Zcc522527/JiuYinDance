from PySide6 import QtWidgets
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default
from Utils.taskMaterials import missing_lingxiao_templates

from DeskPage.settingDialogCommon import apply_spin_values, make_spin_box
from Utils.loadResources import (
    LINGXIAO_CITY_SPEED_PRESET,
    DEFAULT_LINGXIAO_CITY_SETTING,
    get_lingxiao_city_setting,
    update_lingxiao_city_setting,
)


class LingXiaoCitySetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """
    凌霄城单人挑战设置

    这里能调的都是"跑起来之后"的手感参数：点击间隔、技能键序、切目标节奏、单关超时。
    报名/战斗用到的模板图不在这里配，路径固定在 Resources/FilePath.yaml 的 LingXiaoCity 段。
    """

    CUSTOM_PRESET = "自定义"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("凌霄城挑战设置")
        self.setFixedWidth(560)

        self._setting: dict = get_lingxiao_city_setting()
        self._missing_templates: list = missing_lingxiao_templates()

        self._combo_preset = QtWidgets.QComboBox()
        self._combo_preset.addItems(list(LINGXIAO_CITY_SPEED_PRESET.keys()) + [self.CUSTOM_PRESET])

        self._spin_step_delay = self._make_spin_box(0.05, 5.00, 0.05)
        self._spin_click_after = self._make_spin_box(0.02, 3.00, 0.01)
        self._spin_poll = self._make_spin_box(0.10, 5.00, 0.10)

        # 技能键：用逗号分隔，允许字母/数字/F1 这类键名
        self._line_skills = QtWidgets.QLineEdit()
        self._line_skills.setPlaceholderText("例如: 1,2,3,4")
        self._spin_skill_interval = self._make_spin_box(0.20, 5.00, 0.05)
        self._spin_tab_every = QtWidgets.QSpinBox()
        self._spin_tab_every.setRange(1, 20)
        self._spin_tab_every.setSuffix(" 轮")
        self._line_retreat = QtWidgets.QLineEdit()
        self._line_retreat.setPlaceholderText("留空表示不按，例如: 空格 或 5")

        self._spin_fight_timeout = QtWidgets.QSpinBox()
        self._spin_fight_timeout.setRange(30, 1800)
        self._spin_fight_timeout.setSingleStep(10)
        self._spin_fight_timeout.setSuffix(" 秒")

        self._spin_max_sect = QtWidgets.QSpinBox()
        self._spin_max_sect.setRange(0, 10)
        self._spin_max_sect.setSuffix(" 个")
        self._spin_max_sect.setSpecialValueText("全部未完成")

        self._label_tip = QtWidgets.QLabel(
            "用法：角色跑到凌霄城武师(631,13)处点开对话，再启动本任务，脚本会接着完成后面的全部操作。\n"
            "· 技能键就是战斗时循环按的键，按顺序轮流按；技能间隔太短可能因为公共冷却而空放。\n"
            "· 每 N 轮按一次 Tab 切目标，单体技能多的话设小一点。\n"
            "· 单关超时按“一只 BOSS”计时，超时会点退出并按当前进度结算，避免白占时间。\n"
            "· 本周已经打过的势力会自动跳过（识别“已挑战过”标记）。\n"
            "· 鼠标点击与按键全部走幽灵键鼠，执行期间会把驱动延时压到最低，结束后自动恢复。"
        )
        self._label_tip.setWordWrap(True)

        _form = QtWidgets.QFormLayout()
        _form.addRow("速度档位：", self._combo_preset)
        _form.addRow("每步操作延时：", self._spin_step_delay)
        _form.addRow("点击后等待：", self._spin_click_after)
        _form.addRow("界面轮询间隔：", self._spin_poll)
        _form.addRow("战斗技能键：", self._line_skills)
        _form.addRow("技能间隔：", self._spin_skill_interval)
        _form.addRow("切目标间隔：", self._spin_tab_every)
        _form.addRow("低血撤退键：", self._line_retreat)
        _form.addRow("单关超时：", self._spin_fight_timeout)
        _form.addRow("本次最多打：", self._spin_max_sect)

        self._button_save = QtWidgets.QPushButton("保存")
        self._button_restore = QtWidgets.QPushButton("恢复默认")
        self._button_close = QtWidgets.QPushButton("关闭")

        _lay_button = QtWidgets.QHBoxLayout()
        _lay_button.addWidget(self._button_restore)
        _lay_button.addStretch(1)
        _lay_button.addWidget(self._button_save)
        _lay_button.addWidget(self._button_close)

        _lay_main = QtWidgets.QVBoxLayout(self)
        if self._missing_templates:
            _shown = "、".join(self._missing_templates[:5])
            _more = " 等" if len(self._missing_templates) > 5 else ""
            _banner = QtWidgets.QLabel(
                f"⚠ 素材未就绪：还缺 {len(self._missing_templates)} 张模板（{_shown}{_more}）。"
                "请用「工具 → 素材工具 → 凌霄城挑战」补齐，补齐前任务不可启动。")
            _banner.setWordWrap(True)
            _banner.setStyleSheet("color: #b35900; background: #fff4e5; padding: 6px; border: 1px solid #f0c36d; border-radius: 4px;")
            _lay_main.addWidget(_banner)
        _lay_main.addLayout(_form)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addLayout(_lay_button)

        self._combo_preset.currentTextChanged.connect(self._on_preset_changed)
        for _spin in (self._spin_step_delay, self._spin_click_after, self._spin_poll):
            _spin.valueChanged.connect(self._on_value_changed)
        self._button_save.clicked.connect(self.save_setting)
        self._button_restore.clicked.connect(self.restore_default)
        self._button_close.clicked.connect(self.close)

        self.load_setting()
        self._mark_saved()

    @staticmethod
    def _make_spin_box(min_value: float, max_value: float, step: float) -> QtWidgets.QDoubleSpinBox:
        return make_spin_box(min_value, max_value, step, " 秒")

    def _apply_values(self, values: tuple):
        """一组参数写进界面：(每步延时, 点击后等待, 轮询间隔)"""
        apply_spin_values(
            (self._spin_step_delay, self._spin_click_after, self._spin_poll),
            values,
        )

    def load_setting(self):
        """把当前配置加载到界面"""
        preset = self._setting.get("preset", self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(True)
        self._combo_preset.setCurrentText(preset if preset in LINGXIAO_CITY_SPEED_PRESET else self.CUSTOM_PRESET)
        self._combo_preset.blockSignals(False)

        self._apply_values((self._setting["step_delay"],
                            self._setting["click_after_delay"],
                            self._setting["poll_interval"]))
        self._line_skills.setText(",".join(self._setting.get("skill_keys") or []))
        self._spin_skill_interval.setValue(float(self._setting.get("skill_interval", 0.6)))
        self._spin_tab_every.setValue(int(self._setting.get("tab_every_rounds", 3)))
        self._line_retreat.setText(self._setting.get("retreat_key", ""))
        self._spin_fight_timeout.setValue(int(float(self._setting.get("fight_timeout", 150))))
        self._spin_max_sect.setValue(int(self._setting.get("max_sect", 10)))

    def _on_preset_changed(self, preset: str):
        """切档位时自动填推荐值"""
        if preset in LINGXIAO_CITY_SPEED_PRESET:
            self._apply_values(LINGXIAO_CITY_SPEED_PRESET[preset])

    def _on_value_changed(self, _value: float):
        """手改参数就把档位切成自定义"""
        if self._combo_preset.currentText() == self.CUSTOM_PRESET:
            return
        _preset_values = LINGXIAO_CITY_SPEED_PRESET.get(self._combo_preset.currentText())
        _current = (self._spin_step_delay.value(), self._spin_click_after.value(), self._spin_poll.value())
        if _preset_values is None or _current != _preset_values:
            self._combo_preset.blockSignals(True)
            self._combo_preset.setCurrentText(self.CUSTOM_PRESET)
            self._combo_preset.blockSignals(False)

    def _collect_setting(self) -> dict:
        """收集界面上的配置，保留未在界面暴露的键（如 sect_order）"""
        setting = dict(self._setting)
        _skills = [item.strip() for item in self._line_skills.text().replace("，", ",").split(",")]
        _skills = [item for item in _skills if item]
        setting.update({
            "preset": self._combo_preset.currentText(),
            "step_delay": round(self._spin_step_delay.value(), 3),
            "click_after_delay": round(self._spin_click_after.value(), 3),
            "click_before_delay": round(min(self._spin_click_after.value() * 0.4, 0.2), 3),
            "poll_interval": round(self._spin_poll.value(), 3),
            "skill_keys": _skills or list(DEFAULT_LINGXIAO_CITY_SETTING["skill_keys"]),
            "skill_interval": round(self._spin_skill_interval.value(), 3),
            "tab_every_rounds": int(self._spin_tab_every.value()),
            "retreat_key": self._line_retreat.text().strip(),
            "fight_timeout": float(self._spin_fight_timeout.value()),
            "max_sect": int(self._spin_max_sect.value()),
        })
        return setting

    def save_setting(self):
        setting = self._collect_setting()
        if update_lingxiao_city_setting(setting):
            self._setting = setting
            self._mark_saved()
            QtWidgets.QMessageBox.information(self, "提示", "凌霄城设置已保存，下次开始执行任务时生效。")
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败，请检查程序目录是否可写入。")

    def restore_default(self):
        if not confirm_restore_default(self):
            return
        self._setting = dict(DEFAULT_LINGXIAO_CITY_SETTING)
        self._setting["sect_order"] = list(DEFAULT_LINGXIAO_CITY_SETTING["sect_order"])
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = LingXiaoCitySetting()
    w.show()
    app.exec()
