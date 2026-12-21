import sys
from enum import Enum

from PySide6 import QtWidgets, QtCore
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import QApplication
from DeskPage.worldMarket import AutoWorldMarket
from DeskPage.skillSettingDialog import SkillSetting
from Utils.loadResources import get_map_goods_point_list, update_map_goods_point_list
from Utils.taskMaterials import missing_drink_wine_templates, missing_lingxiao_templates


class TaskEnum(Enum):
    dance_grey = "团练授业"
    dance_green = "上下左右(绿/红)"
    open_gift = "9点开卡"
    express_transportation = "押镖任务"
    map_goods_get = "地图采集"
    game_pic_screen = "游戏截图"
    xj_secret_scene = "玄机秘境报名"
    world_market = "世界竞拍"
    day_study_skill = "每日演练"
    farmer_task = "农夫种植"
    challenge_point_2_book = "挑战点兑换书页"
    get_all_goods = "清理禁地包裹"
    auto_open_bag = "自动开包拾取"
    xia_lu_xiang_feng = "狭路相逢报名"
    lingxiao_city = "凌霄城挑战"
    auto_skill = "自动释放技能"
    auto_clicker = "鼠标连点"
    drink_wine = "自动喝酒"
    none_selected = "未选择"


class TaskDayWork(QtWidgets.QWidget):
    """
    每日任务
    """
    def __init__(self):
        super().__init__()

        self.radio_button_dance_grey = QtWidgets.QRadioButton(TaskEnum.dance_grey.value, self)
        self.radio_button_dance_green = QtWidgets.QRadioButton(TaskEnum.dance_green.value, self)
        self.radio_button_open_gift_card = QtWidgets.QRadioButton(TaskEnum.open_gift.value, self)
        self.radio_button_xj_secret_scene = QtWidgets.QRadioButton(TaskEnum.xj_secret_scene.value, self)

        # 第一行
        _lay_out_dance_widget = QtWidgets.QHBoxLayout()
        _lay_out_dance_widget.addWidget(self.radio_button_dance_grey)
        _lay_out_dance_widget.addWidget(self.radio_button_dance_green)
        _lay_out_dance_widget.addWidget(self.radio_button_open_gift_card)

        # 第二行
        _lay_out_dance_widget_2 = QtWidgets.QHBoxLayout()
        _lay_out_dance_widget_2.addWidget(self.radio_button_xj_secret_scene)
        _lay_out_dance_widget_2.addStretch(1)

        _lay_out_day_task = QtWidgets.QVBoxLayout(self)
        _lay_out_day_task.addLayout(_lay_out_dance_widget)
        _lay_out_day_task.addLayout(_lay_out_dance_widget_2)
        _lay_out_day_task.addStretch(1)


class TaskActivity(QtWidgets.QWidget):
    """
    活动任务
    """
    def __init__(self):
        super().__init__()

        _label_express_transportation_run_number = QtWidgets.QLabel("执行次数")
        # 输入运行次数，默认1次
        self.input_line_express_transportation = QtWidgets.QLineEdit()
        self.input_line_express_transportation.setText("1")
        self.input_line_express_transportation.setPlaceholderText("1–99，填 1 即跑 1 次")
        self.input_line_express_transportation.setFixedWidth(70)
        self.input_line_express_transportation.setToolTip("押镖循环执行次数，请填 1 或更大的整数（留空或 0 不会开始）")
        self.input_line_express_transportation.setValidator(QIntValidator())  # 设置整数验证器

        self.radio_express_transportation = QtWidgets.QRadioButton(TaskEnum.express_transportation.value, self)
        push_button_express_transportation = QtWidgets.QPushButton("编辑技能", self)

        _lay_out_activity_widget = QtWidgets.QHBoxLayout()
        _lay_out_activity_widget.setContentsMargins(2, 4, 2, 4)
        _lay_out_activity_widget.addWidget(self.radio_express_transportation)
        _lay_out_activity_widget.addSpacing(12)
        _lay_out_activity_widget.addWidget(_label_express_transportation_run_number)
        _lay_out_activity_widget.addWidget(self.input_line_express_transportation)
        _lay_out_activity_widget.addStretch(1)
        _lay_out_activity_widget.addWidget(push_button_express_transportation)

        push_button_express_transportation.clicked.connect(self.open_skill_setting)
        _lay_out_activity_outer = QtWidgets.QVBoxLayout(self)
        _lay_out_activity_outer.setContentsMargins(0, 0, 0, 0)
        _lay_out_activity_outer.addLayout(_lay_out_activity_widget)
        _lay_out_activity_outer.addStretch(1)

    def open_skill_setting(self):
        """
        打开技能编辑
        :return:
        """
        _skill = SkillSetting(self)
        if not _skill.isVisible():
            _skill.show()
            _skill.load_skill_table("打怪套路")


class TaskOther(QtWidgets.QWidget):

    def __init__(self):
        super().__init__()

        self.widget_world_market = AutoWorldMarket(self)

        self.radio_button_game_pic_screen = QtWidgets.QRadioButton(TaskEnum.game_pic_screen.value, self)
        self.radio_express_auto_buy = QtWidgets.QRadioButton(TaskEnum.world_market.value, self)
        self.radio_day_study_skill = QtWidgets.QRadioButton(TaskEnum.day_study_skill.value, self)
        self.radio_challenge_point_2_book = QtWidgets.QRadioButton(TaskEnum.challenge_point_2_book.value, self)
        self.radio_get_all_goods = QtWidgets.QRadioButton(TaskEnum.get_all_goods.value, self)
        self.radio_auto_open_bag = QtWidgets.QRadioButton(TaskEnum.auto_open_bag.value, self)
        self.radio_xia_lu_xiang_feng = QtWidgets.QRadioButton(TaskEnum.xia_lu_xiang_feng.value, self)
        self.radio_lingxiao_city = QtWidgets.QRadioButton(TaskEnum.lingxiao_city.value, self)
        self._push_lingxiao_setting = QtWidgets.QPushButton("凌霄城设置", self)
        self.radio_auto_skill = QtWidgets.QRadioButton(TaskEnum.auto_skill.value, self)
        self._push_auto_skill_setting = QtWidgets.QPushButton("技能设置", self)
        self.radio_auto_clicker = QtWidgets.QRadioButton(TaskEnum.auto_clicker.value, self)
        self._push_auto_clicker_setting = QtWidgets.QPushButton("连点设置", self)
        self.radio_drink_wine = QtWidgets.QRadioButton(TaskEnum.drink_wine.value, self)
        self._push_drink_wine_setting = QtWidgets.QPushButton("喝酒设置", self)
        self._push_day_study_setting = QtWidgets.QPushButton("演练技能", self)
        self._push_world_market_setting = QtWidgets.QPushButton("竞拍设置", self)
        _inline_buttons = (self._push_lingxiao_setting, self._push_auto_skill_setting,
                           self._push_auto_clicker_setting, self._push_drink_wine_setting,
                           self._push_day_study_setting, self._push_world_market_setting)
        for _btn in _inline_buttons:
            _btn.setFixedHeight(24)
            _btn.setFixedWidth(82)
            _btn.setObjectName("inlineSettingButton")

        # 两列单选 + 右对齐设置按钮：行高固定 24px、不换行不重叠，340x600 下也能完整显示
        _lay_out_other_widget = QtWidgets.QVBoxLayout(self)
        _lay_out_other_widget.setContentsMargins(2, 2, 2, 2)
        _lay_out_other_widget.setSpacing(0)
        _grid_other = QtWidgets.QGridLayout()
        _grid_other.setContentsMargins(0, 0, 0, 0)
        _grid_other.setHorizontalSpacing(4)
        _grid_other.setVerticalSpacing(0)
        _grid_other.setColumnStretch(0, 1)
        _grid_other.setColumnStretch(1, 1)
        _align_radio = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
        _align_btn = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter

        # 每行：(行号, 左侧单选, 并排单选或 None, 右侧设置按钮或 None, 左侧单选是否跨两列)
        _rows = [
            (0, self.radio_button_game_pic_screen, self.radio_day_study_skill, self._push_day_study_setting, False),
            (1, self.radio_express_auto_buy, None, self._push_world_market_setting, True),
            (2, self.radio_challenge_point_2_book, self.radio_get_all_goods, None, False),
            (3, self.radio_auto_open_bag, self.radio_xia_lu_xiang_feng, None, False),
            (4, self.radio_auto_skill, None, self._push_auto_skill_setting, True),
            (5, self.radio_auto_clicker, None, self._push_auto_clicker_setting, True),
            (6, self.radio_lingxiao_city, None, self._push_lingxiao_setting, True),
            (7, self.radio_drink_wine, None, self._push_drink_wine_setting, True),
        ]
        for _row, _left, _right, _btn, _span in _rows:
            _grid_other.addWidget(_left, _row, 0, 1, 2 if _span else 1, _align_radio)
            if _right is not None:
                _grid_other.addWidget(_right, _row, 1, _align_radio)
            if _btn is not None:
                _grid_other.addWidget(_btn, _row, 2, _align_btn)
            _grid_other.setRowMinimumHeight(_row, 24)
        _lay_out_other_widget.addLayout(_grid_other)
        _lay_out_other_widget.addStretch(1)

        # 设置入口挂在各自任务行里，选任务本身不再弹窗
        self._push_day_study_setting.clicked.connect(self.open_skill_setting)
        self._push_world_market_setting.clicked.connect(self.open_world_market)
        self._push_auto_skill_setting.clicked.connect(self.open_auto_skill_setting)
        self._push_auto_clicker_setting.clicked.connect(self.open_auto_clicker_setting)
        self._push_lingxiao_setting.clicked.connect(self.open_lingxiao_city_setting)
        self._push_drink_wine_setting.clicked.connect(self.open_drink_wine_setting)

    def open_skill_setting(self):
        """
        打开每日演练技能编辑
        :return:
        """
        _skill = SkillSetting(self)
        if not _skill.isVisible():
            _skill.show()
            _skill.load_skill_table("演练套路")

    def open_auto_skill_setting(self):
        """
        打开自动释放技能设置
        :return:
        """
        from DeskPage.autoSkillSettingDialog import AutoSkillSetting
        _dialog = AutoSkillSetting(self)
        _dialog.exec()

    def open_auto_clicker_setting(self):
        """
        打开鼠标连点设置
        :return:
        """
        from DeskPage.autoClickerSettingDialog import AutoClickerSetting
        _dialog = AutoClickerSetting(self)
        _dialog.exec()

    def open_lingxiao_city_setting(self):
        """
        打开凌霄城挑战设置
        :return:
        """
        from DeskPage.lingxiaoCitySettingDialog import LingXiaoCitySetting
        _dialog = LingXiaoCitySetting(self)
        _dialog.exec()

    def open_drink_wine_setting(self):
        """
        打开喝酒设置
        :return:
        """
        from DeskPage.drinkWineSettingDialog import DrinkWineSetting
        _dialog = DrinkWineSetting(self)
        _dialog.exec()

    def open_world_market(self):
        """
        打开世界竞拍设置（全程序唯一一份价格表；已打开时不重载，避免丢掉未保存的修改）
        :return:
        """
        if not self.widget_world_market.isVisible():
            try:
                self.widget_world_market.load_product_price()
            except Exception:
                pass
        self.widget_world_market.show()
        self.widget_world_market.raise_()
        self.widget_world_market.activateWindow()


class TaskLifeWork(QtWidgets.QWidget):
    """
    生活技能
    """
    def __init__(self):
        super().__init__()
        # 物资采集
        _label_goods_point_selected = QtWidgets.QLabel("执行路线 ")
        self.combo_box_goods_point_selected = QtWidgets.QComboBox()
        self._push_map_goods_point_setting = QtWidgets.QPushButton("编辑路线", self)
        self._push_map_goods_point_setting.setToolTip("打开采集坐标表格，调整路线与坐标")
        self._push_map_goods_point_setting.clicked.connect(self.open_map_goods_point)
        self.radio_button_map_goods_get = QtWidgets.QRadioButton(TaskEnum.map_goods_get.value, self)

        _lay_out_good_get_widget = QtWidgets.QHBoxLayout()
        _lay_out_good_get_widget.setContentsMargins(2, 4, 2, 4)
        _lay_out_good_get_widget.addWidget(_label_goods_point_selected)
        _lay_out_good_get_widget.addWidget(self.combo_box_goods_point_selected, QtCore.Qt.AlignmentFlag.AlignLeft)
        _lay_out_good_get_widget.addWidget(self._push_map_goods_point_setting)
        _lay_out_good_get_widget.addWidget(self.radio_button_map_goods_get)
        _lay_out_good_get_widget.addStretch(1)

        _label_farmer_number = QtWidgets.QLabel("种植次数 (0:自动判断)")
        self.input_line_farmer_number = QtWidgets.QSpinBox()
        # 为 QSpinBox 添加工具提示说明
        self.input_line_farmer_number.setToolTip(
            "输入不同的数字有不同的效果：\n"
            "• 0: 一直执行，直到没有种子或者肥料时自动停止\n"
            "• 1-999: 指定具体的种植次数\n"
            "• 数字越大，种植次数越多"
        )
        # 设置 QSpinBox 的范围
        self.input_line_farmer_number.setRange(0, 999)  # 设置范围为0-999
        self.input_line_farmer_number.setValue(0)  # 默认值设为0

        self.radio_button_farmer_work = QtWidgets.QRadioButton(TaskEnum.farmer_task.value, self)

        _lay_out_farmer_widget = QtWidgets.QHBoxLayout()
        _lay_out_farmer_widget.addWidget(_label_farmer_number)
        _lay_out_farmer_widget.addWidget(self.input_line_farmer_number, QtCore.Qt.AlignmentFlag.AlignRight)
        _lay_out_farmer_widget.addWidget(self.radio_button_farmer_work, QtCore.Qt.AlignmentFlag.AlignRight)
        _lay_out_farmer_widget.addStretch(1)

        # 完整布局
        _lay_out_life_widget = QtWidgets.QVBoxLayout(self)
        _lay_out_life_widget.addLayout(_lay_out_good_get_widget)
        _lay_out_life_widget.addLayout(_lay_out_farmer_widget)
        _lay_out_life_widget.addStretch(1)

        self._update_combox_map_goods_point()

        self.combo_box_goods_point_selected.currentTextChanged.connect(self._update_selected_line_name)

    def open_map_goods_point(self):
        """打开采集坐标设置表格"""
        from DeskPage.menu_action_map_point_page import MapPointTable
        _dialog = MapPointTable(self)
        _dialog.load_map_goods_point_table()
        _dialog.show()
        _dialog.raise_()
        _dialog.activateWindow()

    def _update_combox_map_goods_point(self):
        """
        更新地图路线的下拉框的值
        """
        self.combo_box_goods_point_selected.clear()

        # 数据更新后继续设置一下默认选项
        point_list: list = get_map_goods_point_list()  # 配置文件中的所有路线
        _line_item: list = []
        _line_selected_name: str = ""
        for point_dict in point_list:
            _line_name: str = point_dict.get("line_name")  # 路线名
            _line_selected: bool = point_dict.get("selected")
            _line_item.append(_line_name)
            if _line_selected:
                _line_selected_name = _line_name
        self.combo_box_goods_point_selected.addItems(_line_item)
        if _line_selected_name != "":
            if self.combo_box_goods_point_selected.currentText() != _line_selected_name:
                self.combo_box_goods_point_selected.setCurrentText(_line_selected_name)
        else:
            # 说明配置文件有问题，没有设置默认路径，那么就默认使用第一个
            if len(point_list) > 0:
                pp_dict: dict = point_list[0]
                _line_name: str = pp_dict.get("line_name")  # 路线名
                self.combo_box_goods_point_selected.setCurrentText(_line_selected_name)

    def _update_selected_line_name(self):
        """
        更新默认选择的路线，方便下次进来后加载
        :return:
        """
        _current_name: str = self.combo_box_goods_point_selected.currentText()
        point_list: list = get_map_goods_point_list()  # 配置文件中的所有路线
        _new_point_list: list = []
        for point_dict in point_list:
            new_line_dict: dict = {"line_name": point_dict.get("line_name"),
                                   "map_point": point_dict.get("map_point"),
                                   'selected': False}
            if point_dict.get("line_name") == _current_name:
                new_line_dict['selected'] = True
            _new_point_list.append(new_line_dict)
        update_map_goods_point_list(_new_point_list)


class TaskFunc(QtWidgets.QTabWidget):
    """任务功能选择区域。

    全窗口只有一个「已选任务」：切换标签页不会改变选中项，开始按钮上直接写明任务名。
    """
    task_changed = QtCore.Signal(object)

    def __init__(self):
        """
        任务功能选择区域
        """
        super().__init__()
        self._selected_task: TaskEnum = TaskEnum.dance_grey
        self._radios: dict = {}
        self._unavailable: dict = {}
        self._switching: bool = False

        self.task_day_work = TaskDayWork()
        self.addTab(self.task_day_work, "每日任务")
        self.task_activity = TaskActivity()
        self.addTab(self.task_activity, "押镖任务")
        self.task_life_work = TaskLifeWork()
        self.addTab(self.task_life_work, "物资采集")
        self.task_other = TaskOther()
        self.addTab(self.task_other, "其他")

        self._bind_radios()
        self._apply_material_state()
        self.set_selected_task(TaskEnum.dance_grey, emit=False)

    def _bind_radios(self):
        pairs = [
            (TaskEnum.dance_grey, self.task_day_work.radio_button_dance_grey),
            (TaskEnum.dance_green, self.task_day_work.radio_button_dance_green),
            (TaskEnum.open_gift, self.task_day_work.radio_button_open_gift_card),
            (TaskEnum.xj_secret_scene, self.task_day_work.radio_button_xj_secret_scene),
            (TaskEnum.express_transportation, self.task_activity.radio_express_transportation),
            (TaskEnum.map_goods_get, self.task_life_work.radio_button_map_goods_get),
            (TaskEnum.farmer_task, self.task_life_work.radio_button_farmer_work),
            (TaskEnum.game_pic_screen, self.task_other.radio_button_game_pic_screen),
            (TaskEnum.world_market, self.task_other.radio_express_auto_buy),
            (TaskEnum.day_study_skill, self.task_other.radio_day_study_skill),
            (TaskEnum.challenge_point_2_book, self.task_other.radio_challenge_point_2_book),
            (TaskEnum.get_all_goods, self.task_other.radio_get_all_goods),
            (TaskEnum.auto_open_bag, self.task_other.radio_auto_open_bag),
            (TaskEnum.xia_lu_xiang_feng, self.task_other.radio_xia_lu_xiang_feng),
            (TaskEnum.lingxiao_city, self.task_other.radio_lingxiao_city),
            (TaskEnum.auto_skill, self.task_other.radio_auto_skill),
            (TaskEnum.auto_clicker, self.task_other.radio_auto_clicker),
            (TaskEnum.drink_wine, self.task_other.radio_drink_wine),
        ]
        for task, radio in pairs:
            self._radios[task] = radio
            radio.toggled.connect(lambda checked, t=task: self._on_radio_toggled(t, checked))

    def _apply_material_state(self):
        """没有素材、注定跑不起来的任务标「素材未就绪」并置灰，不让用户白等。"""
        drink_missing = missing_drink_wine_templates()
        if drink_missing:
            self._unavailable[TaskEnum.drink_wine] = (
                "缺酒名模板：" + "、".join(drink_missing) + "；放到 Resources/ImageTemplate/PicDrinkWine/ 后重启")
        lingxiao_missing = missing_lingxiao_templates()
        if lingxiao_missing:
            self._unavailable[TaskEnum.lingxiao_city] = (
                f"缺 {len(lingxiao_missing)} 张模板（如 {lingxiao_missing[0]}）；可用「素材工具」补全 PicLingXiao 后重启")
        for task, reason in self._unavailable.items():
            radio = self._radios.get(task)
            if radio is None:
                continue
            if "（素材未就绪）" not in radio.text():
                radio.setText(radio.text() + "（素材未就绪）")
            radio.setEnabled(False)
            radio.setToolTip(reason)

    def _on_radio_toggled(self, task: TaskEnum, checked: bool):
        if not checked or self._switching:
            return
        self.set_selected_task(task)

    def set_selected_task(self, task: TaskEnum, emit: bool = True):
        """设置全窗口唯一的已选任务（不依赖当前显示的是哪个标签页）。"""
        if task not in self._radios:
            return
        self._switching = True
        for t, radio in self._radios.items():
            radio.blockSignals(True)
            # 自动互斥的 QRadioButton 不允许直接取消选中，先临时关闭 autoExclusive
            _was_auto = radio.autoExclusive()
            if not (t == task) and radio.isChecked():
                radio.setAutoExclusive(False)
                radio.setChecked(False)
                radio.setAutoExclusive(_was_auto)
            else:
                radio.setChecked(t == task)
            radio.blockSignals(False)
        self._switching = False
        self._selected_task = task
        if emit:
            self.task_changed.emit(task)

    def get_task_active(self) -> TaskEnum:
        """
        获取当前启用了哪个任务（全窗口唯一，不随标签页切换而变）
        :return:
        """
        return self._selected_task

    def selected_task_name(self) -> str:
        task = self._selected_task
        if task == TaskEnum.none_selected:
            return "未选择"
        return task.value

    def is_task_available(self, task: TaskEnum) -> bool:
        return task not in self._unavailable

    def unavailable_reason(self, task: TaskEnum) -> str:
        return self._unavailable.get(task, "")

    def update_radio_enable(self, enable_status: bool):
        """
        将所有按钮，启用或者禁用（素材未就绪的任务始终保持禁用并置灰）
        :param enable_status:
        :return:
        """
        for task, radio_w in self._radios.items():
            if task in self._unavailable:
                radio_w.setEnabled(False)
            else:
                radio_w.setEnabled(bool(enable_status))


if __name__ == '__main__':
    # setTheme(Theme.DARK)

    app = QApplication(sys.argv)
    w = TaskFunc()
    w.show()
    app.exec()
