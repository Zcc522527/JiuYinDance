# -*- coding: utf-8 -*-
"""
自动喝酒(练酒量)设置对话框

能改的:
  * 喝哪几种酒(二锅头/富春水/葡萄酒)，并直接显示每种酒的模板有没有备好
  * 开/关背包的按键(默认 b)
  * 防醉节奏：按酒量档位等(小15/中25/大35/海量45 秒，可改) 或 固定间隔秒数
  * 最多喝几碗(0=不限)、开包等待、点击前后等待
"""
import os

import cv2
from numpy import fromfile
from PySide6 import QtWidgets
from DeskPage.dialog_safety import UnsavedGuardMixin, confirm_restore_default

from DeskPage.settingDialogCommon import make_int_spin, make_spin_box
from Utils.loadResources import (
    DRINK_WINE_CAPACITY_WAIT,
    DRINK_WINE_LIST,
    DEFAULT_DRINK_WINE_SETTING,
    GetConfig,
    get_drink_wine_setting,
    update_drink_wine_setting,
)


class DrinkWineSetting(UnsavedGuardMixin, QtWidgets.QDialog):
    """自动喝酒设置"""

    PACE_ITEMS: tuple = (("按酒量档位", "capacity"), ("固定间隔", "fixed"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("喝酒设置")
        self.setFixedWidth(560)

        self._setting: dict = get_drink_wine_setting()
        self._capacity_wait: dict = dict(DRINK_WINE_CAPACITY_WAIT)
        self._capacity_wait.update(self._setting.get("capacity_wait") or {})
        self._spin_loaded_for: str = ""
        # 输入框当前显示的是哪个档位/模式的秒数（切档位时靠它把旧值存回原处）
        self._shown_mode: str = "capacity"
        self._shown_capacity: str = "小"

        # ---------------- 酒种 ----------------
        self._wine_checks: dict = {}
        self._wine_status_labels: dict = {}
        _template_info = self._read_template_info()
        _lay_wine = QtWidgets.QVBoxLayout()
        for _name, _field in DRINK_WINE_LIST:
            _row = QtWidgets.QHBoxLayout()
            _check = QtWidgets.QCheckBox(_name)
            _label = QtWidgets.QLabel()
            _ready, _detail = _template_info.get(_name, (False, "未知"))
            if _ready:
                _label.setText(f"模板就绪（{_detail}）")
                _label.setStyleSheet("color: #1a7f37;")
            else:
                _label.setText(f"还缺素材：{_detail}")
                _label.setStyleSheet("color: #b35900;")
            self._wine_checks[_name] = _check
            self._wine_status_labels[_name] = _label
            _row.addWidget(_check)
            _row.addWidget(_label)
            _row.addStretch(1)
            _lay_wine.addLayout(_row)

        # ---------------- 基础项 ----------------
        self._line_bag_key = QtWidgets.QLineEdit()
        self._line_bag_key.setMaxLength(8)
        self._line_bag_key.setFixedWidth(80)
        self._line_bag_key.setToolTip("游戏里打开/关闭背包的按键，默认 b")

        self._combo_pace = QtWidgets.QComboBox()
        for _text, _data in self.PACE_ITEMS:
            self._combo_pace.addItem(_text, _data)

        self._combo_capacity = QtWidgets.QComboBox()
        self._combo_capacity.addItems(list(DRINK_WINE_CAPACITY_WAIT.keys()))

        self._spin_wait = make_spin_box(1.0, 600.0, 0.5, " 秒")
        self._spin_wait.setToolTip(
            "档位模式下：当前酒量对应「每碗之间等多少秒」\n"
            "固定间隔模式下：每碗都等这么多秒\n"
            "游戏里酒量小等 buff 到 15 秒、酒量中到 25 秒再喝下一碗不会醉")

        self._spin_max_bowls = make_int_spin(0, 99999, 1, " 碗")
        self._spin_max_bowls.setSpecialValueText("不限")

        self._spin_open_bag_wait = make_spin_box(0.1, 5.0, 0.05, " 秒")
        self._spin_open_bag_wait.setToolTip("按开包键后等多久再截图找酒")

        _form = QtWidgets.QFormLayout()
        _form.addRow("背包按键：", self._line_bag_key)
        _form.addRow("防醉节奏：", self._combo_pace)
        _form.addRow("酒量档位：", self._combo_capacity)
        _form.addRow("每碗等待：", self._spin_wait)
        _form.addRow("最多喝几碗：", self._spin_max_bowls)
        _form.addRow("开包后等待：", self._spin_open_bag_wait)

        self._label_tip = QtWidgets.QLabel(
            "· 素材怎么补：把背包里酒的“名字”小截图按文件名放到 "
            "Resources/ImageTemplate/PicDrinkWine/ 下（二锅头.png / 富春水.png / 葡萄酒.png），"
            "没有模板的酒会自动跳过。\n"
            "· 最多喝几碗填 0 表示一直喝；练酒量推荐先小档位 15 秒试几碗，确认不醉再挂机。\n"
            "· 修改保存后，下一次开始执行任务时生效，无需重启程序。")
        self._label_tip.setWordWrap(True)

        self._button_save = QtWidgets.QPushButton("保存")
        self._button_restore = QtWidgets.QPushButton("恢复默认")
        self._button_close = QtWidgets.QPushButton("关闭")

        _lay_button = QtWidgets.QHBoxLayout()
        _lay_button.addWidget(self._button_restore)
        _lay_button.addStretch(1)
        _lay_button.addWidget(self._button_save)
        _lay_button.addWidget(self._button_close)

        _lay_main = QtWidgets.QVBoxLayout(self)
        _lay_main.addWidget(QtWidgets.QLabel("要喝的酒（可多选，同屏出现多种时按上面顺序优先）："))
        _lay_main.addLayout(_lay_wine)
        _lay_main.addLayout(_form)
        _lay_main.addWidget(self._label_tip)
        _lay_main.addLayout(_lay_button)

        self._combo_pace.currentIndexChanged.connect(self._on_pace_changed)
        self._combo_capacity.currentTextChanged.connect(self._on_capacity_changed)
        self._button_save.clicked.connect(self.save_setting)
        self._button_restore.clicked.connect(self.restore_default)
        self._button_close.clicked.connect(self.close)

        self.load_setting()
        self._mark_saved()

    # ------------------------------------------------------------------ 素材状态

    @staticmethod
    def _read_template_info() -> dict:
        """每种酒的模板文件状态: {酒名: (是否就绪, 说明)}"""
        info: dict = {}
        try:
            _pic = GetConfig().get_drink_wine_pic()
        except Exception:
            return {_name: (False, "读配置失败") for _name, _ in DRINK_WINE_LIST}
        for _name, _field in DRINK_WINE_LIST:
            _path = getattr(_pic, _field, "") or ""
            if not _path or not os.path.isfile(_path):
                info[_name] = (False, f"缺 {_name}.png")
                continue
            try:
                _img = cv2.imdecode(fromfile(_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
                if _img is None or _img.size == 0:
                    info[_name] = (False, "模板文件读不出来")
                else:
                    info[_name] = (True, f"{_img.shape[1]}x{_img.shape[0]}")
            except Exception:
                info[_name] = (False, "模板文件读不出来")
        return info

    # ------------------------------------------------------------------ 界面读写

    def _current_mode(self) -> str:
        return str(self._combo_pace.currentData() or "capacity")

    def _apply_mode_enabled(self):
        """固定间隔模式下不需要酒量档位"""
        self._combo_capacity.setEnabled(self._current_mode() == "capacity")

    def _flush_wait_spin(self):
        """把输入框当前值写回它此刻对应的来源（档位表 或 fixed_interval）"""
        _value = round(float(self._spin_wait.value()), 2)
        if self._shown_mode == "capacity":
            self._capacity_wait[self._shown_capacity] = _value
        else:
            self._setting["fixed_interval"] = _value

    def _reload_wait_spin(self):
        """按当前模式/档位把对应秒数填进输入框"""
        _mode = self._current_mode()
        _capacity = self._combo_capacity.currentText()
        if _mode == "capacity":
            _value = self._capacity_wait.get(_capacity, DRINK_WINE_CAPACITY_WAIT["小"])
        else:
            _value = float(self._setting.get("fixed_interval", 15.0))
        self._shown_mode = _mode
        self._shown_capacity = _capacity
        self._spin_wait.blockSignals(True)
        self._spin_wait.setValue(float(_value))
        self._spin_wait.blockSignals(False)

    def load_setting(self):
        """把配置加载到界面"""
        _wines = set(self._setting.get("wines") or [])
        for _name, _check in self._wine_checks.items():
            _check.setChecked(_name in _wines)
        self._line_bag_key.setText(str(self._setting.get("bag_key", "b")))
        _mode = str(self._setting.get("pace_mode", "capacity"))
        _index = self._combo_pace.findData(_mode)
        self._combo_pace.blockSignals(True)
        self._combo_pace.setCurrentIndex(_index if _index >= 0 else 0)
        self._combo_pace.blockSignals(False)
        self._combo_capacity.blockSignals(True)
        self._combo_capacity.setCurrentText(str(self._setting.get("capacity", "小")))
        self._combo_capacity.blockSignals(False)
        self._apply_mode_enabled()
        self._reload_wait_spin()
        self._spin_max_bowls.setValue(int(self._setting.get("max_bowls", 0)))
        self._spin_open_bag_wait.setValue(float(self._setting.get("open_bag_wait", 0.60)))

    def _on_pace_changed(self, _index: int):
        """切换节奏模式：先把刚才那格的值存好，再载入新模式的值"""
        self._flush_wait_spin()
        self._apply_mode_enabled()
        self._reload_wait_spin()

    def _on_capacity_changed(self, _text: str):
        """切换酒量档位：把上一档改过的秒数存回上一档，再载入新档位的秒数"""
        self._flush_wait_spin()
        self._reload_wait_spin()

    def _collect_setting(self) -> dict:
        """以当前配置为底覆盖界面项，没暴露的键不会被保存动作抹掉"""
        self._flush_wait_spin()
        _setting = dict(self._setting)
        _wines = [name for name, _ in DRINK_WINE_LIST if self._wine_checks[name].isChecked()]
        _setting.update({
            "wines": _wines,
            "bag_key": self._line_bag_key.text().strip() or "b",
            "pace_mode": self._current_mode(),
            "capacity": self._combo_capacity.currentText(),
            "capacity_wait": dict(self._capacity_wait),
            "fixed_interval": round(float(self._setting.get("fixed_interval", 15.0)), 2),
            "max_bowls": int(self._spin_max_bowls.value()),
            "open_bag_wait": round(float(self._spin_open_bag_wait.value()), 2),
        })
        return _setting

    def save_setting(self):
        """保存配置"""
        _setting = self._collect_setting()
        if update_drink_wine_setting(_setting):
            self._setting = _setting
            self._mark_saved()
            QtWidgets.QMessageBox.information(self, "提示", "喝酒配置已保存，下次开始执行任务时生效。")
        else:
            QtWidgets.QMessageBox.warning(self, "提示", "保存失败，请检查程序目录是否可写入。")

    def restore_default(self):
        """恢复默认配置"""
        if not confirm_restore_default(self):
            return
        self._setting = dict(DEFAULT_DRINK_WINE_SETTING)
        self._setting["capacity_wait"] = dict(DRINK_WINE_CAPACITY_WAIT)
        self._capacity_wait = dict(DRINK_WINE_CAPACITY_WAIT)
        self.load_setting()
        self.save_setting()


if __name__ == '__main__':
    import sys

    app = QtWidgets.QApplication(sys.argv)
    w = DrinkWineSetting()
    w.show()
    app.exec()
