import os
import time

from PySide6 import QtCore, QtGui, QtWidgets

from DeskFunc.QThTask.QthMapGoods import MapGoodsQth
from DeskFunc.QThTask.QthMoneyCard import OpenGiftCard
from DeskPage.fuctionPage import TaskEnum
from DeskPage.mainPage import MainUI
from Utils.FindWindowsImage import WindowsHandle, WindowsCapture
from Utils.GlobalMouseListener import GlobalMouseListener
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import GetGhostDriver, SetGhostBoards, SetGhostMouse
from Utils.dataClass import GhostDll
from Utils.loadResources import GetConfig, get_map_goods_point_list_by_selected

from DeskFunc.QThTask.QthDance import DanceThByFindPic
from DeskFunc.QThTask.QthScreen import ScreenGameQth
from DeskFunc.QThTask.QthTruck import TruckTaskFightMonsterQth, TruckCarTaskQth
from DeskFunc.QThTask.QthMyFight import MyFightXJ
from DeskFunc.QThTask.QthWorldMarket import WorldMarketGetGoodsQth
from DeskFunc.QThTask.QthDaySkillDance import SkillDanceQth
from DeskFunc.QThTask.QthFarmerPickingCrops import FarmerPickingCropsQth
from DeskFunc.QThTask.QthChallengePoint2LuckyMoney import ChallengePoint2LuckyMoney
from DeskFunc.QThTask.QthGetAllGoods import GetAllGoodsQth
from DeskFunc.QThTask.QthOpenBagPickup import OpenBagPickupQth
from DeskFunc.QThTask.QthXiaLuXiangFeng import XiaLuXiangFengQth
from DeskFunc.QThTask.QthAutoSkill import AutoSkillQth
from DeskFunc.QThTask.QthAutoClicker import AutoClickerQth
from DeskFunc.QThTask.QthLingXiaoCity import LingXiaoCityQth
from DeskFunc.QThTask.QthDrinkWine import DrinkWineQth
from Utils.version import APP_NAME, APP_TITLE
from Utils.appConfigStore import read_ini_value, write_ini_value


_windows_hwnd_save: dict = {}
_run_task_status: bool = False  # 任务执行状态


class TaskConnect(MainUI):

    """
    页面按钮和任务的关联类
    """

    def __init__(self):
        super().__init__()
        # 放在 __init__ 里而不是类属性：类属性会在 import 阶段就读配置文件，
        # 配置文件缺失/写坏时整个模块导入失败，连界面都出不来，只能看到一串堆栈。
        # 挪进来以后至少 QApplication 已经起来了，异常在正常启动流程里报。
        self.file_config = GetConfig()
        self._driver_ready = False
        self._active_task_name: str = ""
        self._force_quit = False
        self._close_to_tray = False
        self._always_on_top = False
        self._tray = None
        self._config_menu = None
        self._init_window_options_menu()
        self._init_tray()
        self.task_tab_windows.task_changed.connect(self._on_task_changed)
        self.windows_get.selection_changed.connect(self._refresh_run_button_state)
        self._init_driver()
        self._init_game_windows_hwnd()

        # 设置全局热键/鼠标监听开关
        self.global_mouse_monitoring = False
        self.global_mouse_listener = None
        # 已通知停止、但线程还没退干净的监听器（必须保留引用，否则运行中的 QThread 被回收会卡死）
        self._retired_mouse_listeners = []

        # 把线程都加载进来
        self.qth_dance = DanceThByFindPic()  # 团练授业、势力修炼
        self.qth_cap_pic = ScreenGameQth()  # 游戏截图
        self.qht_open_gift = OpenGiftCard()  # 9点开卡
        self.qth_map_get = MapGoodsQth()  # 地图采集
        self.qth_truck_fight_monster = TruckTaskFightMonsterQth()  # 运镖打怪
        self.qth_truck_find = TruckCarTaskQth()  # 接镖
        self.qht_my_fight = MyFightXJ()  # 我的战斗
        self.qth_market = WorldMarketGetGoodsQth()  # 世界竞拍
        self.qth_skill_dance = SkillDanceQth()  # 每日演练(跟着NPC出招)
        self.qth_farmer_picking_crops = FarmerPickingCropsQth()  # 自动种地
        self.qth_change_2_book = ChallengePoint2LuckyMoney()  # 挑战点换书页
        self.qth_get_all_goods = GetAllGoodsQth()  # 清理禁地包裹
        self.qth_open_bag = OpenBagPickupQth()  # 自动开包拾取
        self.qth_xia_lu_xiang_feng = XiaLuXiangFengQth()  # 狭路相逢报名
        self.qth_auto_skill = AutoSkillQth()  # 自动释放技能
        self.qth_auto_clicker = AutoClickerQth()  # 鼠标连点
        self.qth_lingxiao_city = LingXiaoCityQth()  # 凌霄城单人挑战
        self.qth_drink_wine = DrinkWineQth()  # 自动喝酒(练酒量)

        # 线程的信号槽连接
        # 团练授业
        self.qth_dance.sin_out.connect(self.log_print)  # 执行日志打印
        self.qth_dance.status_bar.connect(self.status_bar.update_execute_num)  # 右下角显示执行了几次
        self.qth_dance.sin_run_status.connect(self._update_task_run_status)
        # 窗口截图
        self.qth_cap_pic.sin_out.connect(self.log_print)
        self.qth_cap_pic.status_bar.connect(self.status_bar.update_execute_num)  # 右下角显示执行了几次
        self.qth_cap_pic.sin_run_status.connect(self._update_task_run_status)
        # 9点开卡
        self.qht_open_gift.sin_out.connect(self.log_print)
        self.qht_open_gift.status_bar.connect(self.status_bar.update_execute_num)  # 右下角显示执行了几次
        self.qht_open_gift.sin_run_status.connect(self._update_task_run_status)
        # 地图采集
        self.qth_map_get.sin_out.connect(self.log_print)
        self.qth_map_get.status_bar.connect(self.status_bar.update_execute_num)  # 右下角显示执行了几次
        self.qth_map_get.sin_run_status.connect(self._update_task_run_status)
        # 押镖
        self.qth_truck_fight_monster.sin_out.connect(self.log_print)
        self.qth_truck_find.sin_out.connect(self.log_print)
        self.qth_truck_fight_monster.next_step.connect(self.truck_task_func_switch)
        self.qth_truck_find.next_step.connect(self.truck_task_func_switch)
        self.qth_truck_find.sin_run_status.connect(self._update_task_run_status)
        # 我的战斗-玄机秘境
        self.qht_my_fight.sin_out.connect(self.log_print)
        self.qht_my_fight.status_bar.connect(self.status_bar.update_execute_num)
        self.qht_my_fight.sin_run_status.connect(self._update_task_run_status)
        # 世界竞拍
        self.qth_market.sin_run_status.connect(self._update_task_run_status)
        self.qth_market.sin_out.connect(self.log_print)

        # 每日演练
        self.qth_skill_dance.sin_out.connect(self.log_print)
        self.qth_skill_dance.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_skill_dance.sin_run_status.connect(self._update_task_run_status)
        # 农作物种植
        self.qth_farmer_picking_crops.sin_out.connect(self.log_print)
        self.qth_farmer_picking_crops.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_farmer_picking_crops.sin_run_status.connect(self._update_task_run_status)
        # 挑战点换书页
        self.qth_change_2_book.sin_out.connect(self.log_print)
        self.qth_change_2_book.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_change_2_book.sin_run_status.connect(self._update_task_run_status)
        # 获取所有物品
        self.qth_get_all_goods.sin_out.connect(self.log_print)
        self.qth_get_all_goods.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_get_all_goods.sin_run_status.connect(self._update_task_run_status)
        # 自动开包拾取
        self.qth_open_bag.sin_out.connect(self.log_print)
        self.qth_open_bag.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_open_bag.sin_run_status.connect(self._update_task_run_status)
        # 狭路相逢报名
        self.qth_xia_lu_xiang_feng.sin_out.connect(self.log_print)
        self.qth_xia_lu_xiang_feng.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_xia_lu_xiang_feng.sin_run_status.connect(self._update_task_run_status)
        # 凌霄城挑战
        self.qth_lingxiao_city.sin_out.connect(self.log_print)
        self.qth_lingxiao_city.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_lingxiao_city.sin_run_status.connect(self._update_task_run_status)
        # 自动释放技能
        self.qth_auto_skill.sin_out.connect(self.log_print)
        self.qth_auto_skill.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_auto_skill.sin_run_status.connect(self._update_task_run_status)
        # 鼠标连点
        self.qth_auto_clicker.sin_out.connect(self.log_print)
        self.qth_auto_clicker.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_auto_clicker.sin_run_status.connect(self._update_task_run_status)
        # 自动喝酒
        self.qth_drink_wine.sin_out.connect(self.log_print)
        self.qth_drink_wine.status_bar.connect(self.status_bar.update_execute_num)
        self.qth_drink_wine.sin_run_status.connect(self._update_task_run_status)

        # GUI的按钮的信号槽
        self.windows_get.push_button_run_windows.clicked.connect(self.run_task)  # 执行任务
        self.windows_get.push_button_get_windows.clicked.connect(self._init_game_windows_hwnd)  # 获取窗口
        self.windows_get.push_button_test_windows.clicked.connect(self.test_hwnd)  # 测试窗口

    def _all_task_threads(self) -> tuple:
        """
        所有任务线程的唯一清单。

        原来 closeEvent 和 _stop_run_task 各自手写一份，新增任务时只改一处就会漏
        （凌霄城挑战就漏在退出等待里，押镖漏在停止按钮里）。统一到这里取，
        以后加任务只改这一个方法。
        """
        return (
            self.qth_dance,                 # 团练授业/势力修炼
            self.qth_cap_pic,               # 窗口截图
            self.qht_open_gift,             # 9点开卡
            self.qth_map_get,               # 地图采集
            self.qth_truck_find,            # 押镖-接镖
            self.qth_truck_fight_monster,   # 押镖-打怪
            self.qht_my_fight,              # 我的战斗
            self.qth_market,                # 世界竞拍
            self.qth_skill_dance,           # 每日演练
            self.qth_farmer_picking_crops,  # 自动种地
            self.qth_change_2_book,         # 挑战点换书页
            self.qth_get_all_goods,         # 清理禁地包裹
            self.qth_open_bag,              # 自动开包拾取
            self.qth_xia_lu_xiang_feng,     # 狭路相逢
            self.qth_lingxiao_city,         # 凌霄城挑战
            self.qth_auto_skill,            # 自动释放技能
            self.qth_auto_clicker,          # 鼠标连点
            self.qth_drink_wine,            # 自动喝酒
        )

    # ------------------------------------------------------------------ 窗口选项 / 托盘

    def _init_window_options_menu(self):
        """在「配置」菜单追加窗口行为开关：关闭到托盘、窗口置顶。"""
        for action in self.menuBar().actions():
            menu = action.menu()
            if menu is not None and "配置" in action.text().replace("&", ""):
                self._config_menu = menu
                break
        if self._config_menu is None:
            self._config_menu = self.menuBar().addMenu("配置")
        self._config_menu.addSeparator()
        # 两个窗口偏好写入 app_config.ini，重启后仍保留
        self._close_to_tray = self._read_ui_flag("close_to_tray", False)
        self._always_on_top = self._read_ui_flag("always_on_top", False)
        self.action_close_to_tray = QtGui.QAction("关闭时最小化到托盘（任务后台继续）", self)
        self.action_close_to_tray.setCheckable(True)
        self.action_close_to_tray.setChecked(self._close_to_tray)
        self._config_menu.addAction(self.action_close_to_tray)
        self.action_always_on_top = QtGui.QAction("窗口置顶", self)
        self.action_always_on_top.setCheckable(True)
        self.action_always_on_top.setChecked(self._always_on_top)
        self._config_menu.addAction(self.action_always_on_top)
        self.action_close_to_tray.toggled.connect(self._on_close_to_tray_toggled)
        self.action_always_on_top.toggled.connect(self._on_always_on_top_toggled)
        if self._always_on_top:
            self.setWindowFlag(QtCore.Qt.WindowType.WindowStaysOnTopHint, True)

    @staticmethod
    def _read_ui_flag(key: str, fallback: bool = False) -> bool:
        """读取 app_config.ini [ui] 段的布尔开关；文件缺失/损坏时用默认值。"""
        raw = read_ini_value("app_config.ini", "ui", key, None)
        if raw is None:
            return fallback
        return str(raw).strip().lower() in ("1", "true", "yes", "on")

    @staticmethod
    def _write_ui_flag(key: str, value: bool) -> bool:
        """写入 app_config.ini [ui] 段；只改这一个键，保留其他配置与注释。"""
        return write_ini_value("app_config.ini", "ui", key, "1" if value else "0")

    def _on_close_to_tray_toggled(self, checked: bool):
        self._close_to_tray = bool(checked)
        if not self._write_ui_flag("close_to_tray", self._close_to_tray):
            self.log_print("保存「关闭时最小化到托盘」设置失败：程序目录不可写入，本次运行仍生效")
        if checked and self._tray is None:
            self.log_print("当前系统不支持系统托盘，无法最小化到托盘")

    def _on_always_on_top_toggled(self, checked: bool):
        self._always_on_top = bool(checked)
        was_visible = self.isVisible()
        self.setWindowFlag(QtCore.Qt.WindowType.WindowStaysOnTopHint, self._always_on_top)
        if was_visible:
            self.show()
        if not self._write_ui_flag("always_on_top", self._always_on_top):
            self.log_print("保存「窗口置顶」设置失败：程序目录不可写入，本次运行仍生效")

    def _init_tray(self):
        """系统托盘：后台运行时可恢复窗口 / 停止任务 / 退出。"""
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = None
            return
        icon = self.windowIcon()
        if icon.isNull():
            icon = QtGui.QIcon("./_internal/Resources/logo/logo.ico")
        tray = QtWidgets.QSystemTrayIcon(icon, self)
        tray.setToolTip(APP_TITLE)
        menu = QtWidgets.QMenu()
        act_show = menu.addAction("显示主窗口")
        act_show.triggered.connect(self._show_from_tray)
        self._tray_action_stop = menu.addAction("停止当前任务")
        self._tray_action_stop.triggered.connect(self._stop_from_tray)
        menu.addSeparator()
        act_quit = menu.addAction("退出程序")
        act_quit.triggered.connect(self._quit_from_tray)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _on_tray_activated(self, reason):
        if reason in (QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
                      QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick):
            self._show_from_tray()

    def _show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _stop_from_tray(self):
        if _run_task_status:
            self._stop_from_ui()

    def _quit_from_tray(self):
        self._force_quit = True
        self.close()
        if not self._force_quit:
            # 关窗被取消（例如竞拍表有未保存修改点了「取消」），不退出
            return
        QtWidgets.QApplication.quit()

    def _shutdown_all(self):
        """停监听、停全部任务线程并等待退出、关闭设备（真正退出时调用）。"""
        try:
            self.toggle_global_mouse_monitoring(False)
            self._stop_run_task()
            for _th in self._all_task_threads():
                if _th.isRunning():
                    _th.wait(3000)
            try:
                if GetGhostDriver.dll is not None:
                    SetGhostBoards().close_device()
            except Exception:
                pass
        except Exception:
            pass

    def closeEvent(self, event):
        """
        关闭窗口：任务运行中先确认；支持最小化到托盘后台继续；真正退出时停线程关设备。
        """
        if self._force_quit:
            if not self._hide_child_windows():
                self._force_quit = False
                event.ignore()
                return
            self._shutdown_all()
            event.accept()
            return
        if _run_task_status:
            msg = QtWidgets.QMessageBox(self)
            msg.setWindowTitle("任务正在运行")
            msg.setIcon(QtWidgets.QMessageBox.Icon.Question)
            msg.setText(f"「{self._active_task_name or '当前任务'}」正在运行。\n"
                        "关闭窗口会停止任务；也可以最小化到托盘让它在后台继续。")
            _btn_min = msg.addButton("最小化到托盘", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            _btn_exit = msg.addButton("停止并退出", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
            _btn_cancel = msg.addButton("取消", QtWidgets.QMessageBox.ButtonRole.RejectRole)
            msg.setDefaultButton(_btn_cancel)
            if self._tray is None:
                _btn_min.setEnabled(False)
                _btn_min.setToolTip("当前系统不支持托盘")
            msg.exec()
            _clicked = msg.clickedButton()
            if _clicked is _btn_min and self._tray is not None:
                if not self._hide_child_windows():
                    event.ignore()
                    return
                self.hide()
                if self._tray is not None:
                    self._tray.showMessage(APP_NAME, "任务仍在后台运行，双击托盘图标可恢复窗口。",
                                           QtWidgets.QSystemTrayIcon.MessageIcon.Information, 3000)
                event.ignore()
                return
            if _clicked is not _btn_exit:
                event.ignore()
                return
            if not self._hide_child_windows():
                event.ignore()
                return
            self._shutdown_all()
            event.accept()
            return
        if self._close_to_tray and self._tray is not None:
            if not self._hide_child_windows():
                event.ignore()
                return
            self.hide()
            self._tray.showMessage(APP_NAME, "已最小化到托盘，右键托盘图标可退出。",
                                   QtWidgets.QSystemTrayIcon.MessageIcon.Information, 2500)
            event.ignore()
            return
        if not self._hide_child_windows():
            event.ignore()
            return
        self._shutdown_all()
        event.accept()

    def _hide_child_windows(self) -> bool:
        """主窗口退出/收托盘时，把独立显示的子窗口（世界竞拍价格表）一起收掉，避免进程残留。
        竞拍表有未保存修改时走它自己的 closeEvent 确认：点「确定」才收起，点「取消」保持可见并返回 False，
        调用方据此取消本次关窗/收托盘，避免静默丢弃未保存的竞拍价格。"""
        try:
            market = getattr(self.task_tab_windows.task_other, "widget_world_market", None)
            if market is not None and market.isVisible():
                # close() 无条件触发 closeEvent：无修改或有修改但已确认时隐藏并返回 True；
                # 有未保存修改且用户点「取消」时返回 False 且窗口仍在。
                if not market.close():
                    return False
        except Exception:
            pass
        return True

    def _init_driver(self):
        """
        初始化幽灵键鼠的驱动
        :return:
        """
        ghost_tools_dir: GhostDll = self.file_config.get_dll_ghost()
        GetGhostDriver(dll_path=ghost_tools_dir.dll_ghost)
        if GetGhostDriver.dll is not None:
            SetGhostBoards().open_device()  # 启动幽灵键鼠标
            if SetGhostBoards().check_usb_connect():
                self._driver_ready = True
                self.log_print("幽灵键鼠已就绪（USB 连接正常）。\n如有疑问，请查看「帮助」→「功能说明」")
                SetGhostMouse().set_mouse_movement_speed(8)  # 初始化鼠标移动速度
                return True
            self._driver_ready = False
            self.log_print("没有检测到幽灵键鼠 U 盘：请把 U 盘插到 USB 口后重新打开本程序"
                           "（购买/安装说明见「帮助」→「功能说明」）")
        else:
            self._driver_ready = False
            self.log_print("幽灵键鼠驱动加载失败：请确认程序目录完整，或重新解压程序后再试"
                           "（说明见「帮助」→「功能说明」）")
        self._refresh_run_button_state()
        return False

    """
    监听一下鼠标中键，按下的话表示结束任务
    """

    def toggle_global_mouse_monitoring(self, enable: bool):
        """切换全局鼠标监听状态"""
        self.global_mouse_monitoring = enable
        listener = self.global_mouse_listener

        if enable:
            if listener is None or not listener.isRunning():
                listener = GlobalMouseListener()
                listener.middle_clicked.connect(self.listener_task_run_status)
                self.global_mouse_listener = listener
                listener.start()
            return

        # 关闭监听：只发停止信号，不在 UI 线程里等。
        # 原来的写法 stop() 之后立刻把对象置 None，运行中的 QThread 被 GC 回收会直接卡死进程。
        if listener is not None:
            listener.stop()
            self.global_mouse_listener = None
            self._retired_mouse_listeners.append(listener)

            def _retire(finished_listener=listener):
                if finished_listener in self._retired_mouse_listeners:
                    self._retired_mouse_listeners.remove(finished_listener)

            listener.finished.connect(_retire)

    def listener_task_run_status(self):
        """
        监听鼠标中间是否被按下，按下的话表示需要停止任务
        :return:
        """
        global _run_task_status
        if _run_task_status:
            self.log_print("监听到鼠标中键被按下,当前任务结束")
        _run_task_status = False
        self._stop_run_task()

    @staticmethod
    def _hwnd_label(hwnd) -> str:
        for _name, _value in _windows_hwnd_save.items():
            if _value == hwnd:
                return _name
        return str(hwnd)

    def _has_game_window(self) -> bool:
        """以当前勾选的窗口为准（游戏全关后再点获取窗口，旧句柄不会残留）。"""
        return len(self.windows_get.get_windows_checked()) > 0

    @staticmethod
    def _restyle_button(button):
        try:
            button.style().unpolish(button)
            button.style().polish(button)
        except Exception:
            pass

    def _refresh_run_button_state(self):
        """按「是否运行中 / 驱动是否就绪 / 是否有游戏窗口 / 任务素材是否就绪」统一决定主按钮。"""
        global _run_task_status
        btn = self.windows_get.push_button_run_windows
        if _run_task_status:
            return
        task = self.task_tab_windows.get_task_active()
        task_name = self.task_tab_windows.selected_task_name()
        if task != TaskEnum.none_selected and not self.task_tab_windows.is_task_available(task):
            btn.setText(f"{task_name}（素材未就绪）")
            btn.setEnabled(False)
            btn.setObjectName("runButton")
        elif not self._driver_ready:
            btn.setText("未检测到幽灵键鼠")
            btn.setEnabled(False)
            btn.setObjectName("runButton")
        elif not self._has_game_window():
            btn.setText("未找到游戏窗口")
            btn.setEnabled(False)
            btn.setObjectName("runButton")
        else:
            btn.setText(f"开始执行：{task_name}")
            btn.setEnabled(True)
            btn.setObjectName("runButton")
        self._restyle_button(btn)

    def _on_task_changed(self, _task):
        global _run_task_status
        if not _run_task_status:
            self._refresh_run_button_state()

    def _init_game_windows_hwnd(self):
        """
        检查一下游戏窗口
        :return:
        """
        global _windows_hwnd_save

        def __save_dict(hwnd_list: list):
            """
            将获取到的窗口句柄放入全局变量中方便调用
            """
            _windows_hwnd_save.clear()
            for index_h in range(len(hwnd_list)):
                _windows_hwnd_save[f"窗口:{index_h+1}"] = hwnd_list[index_h]

        _windows_list: list = WindowsHandle().get_windows_handle()
        # 同一个窗口句柄只保留一份，避免重复计数把单窗口任务判成多开
        _unique_windows: list = []
        for _h in _windows_list:
            if _h not in _unique_windows:
                _unique_windows.append(_h)
        if len(_unique_windows) == 0:
            self.log_print("未找到游戏窗口：请先打开游戏并进入经典模式，再点「获取窗口」")
            _windows_hwnd_save.clear()
            self.windows_get.push_button_test_windows.setEnabled(False)
            self.windows_get.get_windows([])
            self._refresh_run_button_state()
        else:
            self.windows_get.push_button_test_windows.setEnabled(True)
            __save_dict(_unique_windows)
            self.windows_get.get_windows(list(_windows_hwnd_save.keys()))
            self._refresh_run_button_state()

    def _get_windows_hwnd_list(self) -> list:
        """
        获取当前窗口有哪些窗口句柄被勾选了（去重并保持勾选顺序）
        :return:
        """
        _checked_name_list: list = self.windows_get.get_windows_checked()
        xx_hwnd_list: list = []
        for _name in _checked_name_list:
            _hwnd = _windows_hwnd_save.get(_name)
            if _hwnd is not None and _hwnd not in xx_hwnd_list:
                xx_hwnd_list.append(_hwnd)
        return xx_hwnd_list

    def test_hwnd(self):
        """
        检测窗口是否存在
        :return:
        """
        _checked_name_list: list = self.windows_get.get_windows_checked()
        if len(_checked_name_list) == 0:
            self.log_print("请先点「获取窗口」并勾选至少一个游戏窗口")
            return None
        for _name in _checked_name_list:
            hwnd = _windows_hwnd_save.get(_name)
            if hwnd is None:
                continue
            if WindowsCapture().windows_handle_visible(hwnd):
                WindowsHandle().activate_windows(hwnd)
                time.sleep(0.2)
                self.log_print(f"已切到 {_name}（句柄 {hwnd}）")
                time.sleep(1)
            else:
                self.log_print(f"{_name} 未显示，请检查游戏窗口是否被最小化或关闭")
        return None

    def _restore_idle_ui(self):
        global _run_task_status
        _run_task_status = False
        self._active_task_name = ""
        try:
            self.status_bar.set_running_task("")
        except Exception:
            pass
        self._refresh_run_button_state()

    def _start_failure(self, message: str, detail: str = ""):
        self.log_print(message)
        if detail:
            self.log_print(detail)
        self._restore_idle_ui()
        return False

    def _stop_from_ui(self):
        self.log_print(f"正在停止：{self._active_task_name or '当前任务'}…")
        self.windows_get.push_button_run_windows.setText("停止中...")
        self.windows_get.push_button_run_windows.setEnabled(False)
        self.toggle_global_mouse_monitoring(False)
        self._stop_run_task()

    def run_task(self):
        """
        执行任务 / 停止任务
        :return:
        """
        global _run_task_status

        if _run_task_status:
            self._stop_from_ui()
            return None

        _checked_hwnd_list: list = self._get_windows_hwnd_list()

        def _need_single_window(action_name: str) -> bool:
            if len(_checked_hwnd_list) > 1:
                self.log_print(f"「{action_name}」只支持 1 个游戏窗口，请只勾选 1 个窗口后重试")
                self._restore_idle_ui()
                return False
            return True

        _widget_radio_enum: TaskEnum = self.task_tab_windows.get_task_active()
        if _widget_radio_enum == TaskEnum.none_selected:
            self.log_print("请先选择一个任务")
            return False
        if not self.task_tab_windows.is_task_available(_widget_radio_enum):
            self.log_print(f"「{_widget_radio_enum.value}」素材未就绪："
                           f"{self.task_tab_windows.unavailable_reason(_widget_radio_enum)}")
            return False
        if not self._driver_ready:
            self.log_print("没有检测到幽灵键鼠 U 盘：请把 U 盘插到 USB 口后重新打开本程序"
                           "（购买/安装说明见「帮助」→「功能说明」）")
            return False
        if len(_checked_hwnd_list) == 0:
            self.log_print("请先点「获取窗口」并勾选至少一个游戏窗口")
            return False

        self.log_clear()
        self.log_print(f"开始执行：{_widget_radio_enum.value}")
        self._active_task_name = _widget_radio_enum.value

        try:
            if _widget_radio_enum == TaskEnum.dance_grey:
                """
                团练授业
                """
                self.qth_dance.init_task_param(hwnd_list=_checked_hwnd_list, dance_type="grey")
                self.qth_dance.start()
            elif _widget_radio_enum == TaskEnum.dance_green:
                """
                绿色的 上下左右
                """
                self.qth_dance.init_task_param(hwnd_list=_checked_hwnd_list, dance_type="green")
                self.qth_dance.start()
            elif _widget_radio_enum == TaskEnum.game_pic_screen:
                """
                窗口截图
                """
                self.qth_cap_pic.get_param(windows_handle_list=_checked_hwnd_list, pic_save_path="./")
                self.qth_cap_pic.start()
            elif _widget_radio_enum == TaskEnum.open_gift:
                """
                9点开卡
                """
                self.qht_open_gift.get_param(_checked_hwnd_list)
                self.qht_open_gift.start()
            elif _widget_radio_enum == TaskEnum.map_goods_get:
                """
                地图物资采集
                """
                if not _need_single_window("地图采集"):
                    return False
                _map_point_list: list = get_map_goods_point_list_by_selected()
                _line_map_name: str = self.task_tab_windows.task_life_work.combo_box_goods_point_selected.currentText()
                if len(_map_point_list) == 0:
                    return self._start_failure(f"「地图采集」路线 {_line_map_name} 没有坐标，请到「配置 → 采集路线…」补全后再试")
                self.qth_map_get.get_param(windows_handle=_checked_hwnd_list[0], map_goods_point_list=_map_point_list)
                self.qth_map_get.start()
            elif _widget_radio_enum == TaskEnum.express_transportation:
                """
                押镖
                """
                if not _need_single_window("押镖任务"):
                    return False
                _text: str = self.task_tab_windows.task_activity.input_line_express_transportation.text().strip()
                try:
                    _truck_car_sum: int = int(_text)
                    if _truck_car_sum < 1:
                        raise ValueError("too small")
                except ValueError:
                    return self._start_failure(
                        f"「押镖任务」的执行次数请填 1 或更大的整数（当前为“{_text}”，留空时请填 1）")
                self.qth_truck_find.get_param(_checked_hwnd_list[0], _truck_car_sum)
                self.qth_truck_find.start()
            elif _widget_radio_enum == TaskEnum.xj_secret_scene:
                """
                我的战斗-玄机秘境
                """
                self.qht_my_fight.get_param(_checked_hwnd_list)
                self.qht_my_fight.start()
            elif _widget_radio_enum == TaskEnum.world_market:
                """
                世界竞拍
                """
                if not _need_single_window("世界竞拍"):
                    return False
                _market_widget = self.task_tab_windows.task_other.widget_world_market
                _product: list = _market_widget.get_table_content()
                if not any(str(_row.get("max_price", "")).strip() for _row in _product):
                    return self._start_failure("世界竞拍：还没有填任何「最大竞拍价格」，请点「竞拍设置」填好并保存后再开始")
                _scan_product_num: int = int(_market_widget.scan_product_num_select.currentText())
                self.qth_market.get_param(_checked_hwnd_list[0], product_price_list=_product,
                                          scan_product_num=_scan_product_num)
                self.qth_market.start()
            elif _widget_radio_enum == TaskEnum.day_study_skill:
                """
                每日演练
                """
                if not _need_single_window("每日演练"):
                    return False
                self.qth_skill_dance.get_param(_checked_hwnd_list)
                self.qth_skill_dance.start()
            elif _widget_radio_enum == TaskEnum.farmer_task:
                """
                农夫任务
                """
                if not _need_single_window("农夫种植"):
                    return False
                _scan_product_num: int = (self.task_tab_windows.task_life_work.input_line_farmer_number.value())
                self.qth_farmer_picking_crops.get_param(_checked_hwnd_list[0], _scan_product_num)
                self.qth_farmer_picking_crops.start()
            elif _widget_radio_enum == TaskEnum.challenge_point_2_book:
                """
                挑战点兑换书页
                """
                if not _need_single_window("挑战点兑换书页"):
                    return False
                self.qth_change_2_book.init_task_param(_checked_hwnd_list[0])
                self.qth_change_2_book.start()
            elif _widget_radio_enum == TaskEnum.get_all_goods:
                self.qth_get_all_goods.get_param(_checked_hwnd_list)
                self.qth_get_all_goods.start()
            elif _widget_radio_enum == TaskEnum.auto_open_bag:
                self.qth_open_bag.get_param(_checked_hwnd_list)
                self.qth_open_bag.start()
            elif _widget_radio_enum == TaskEnum.xia_lu_xiang_feng:
                """
                狭路相逢报名
                """
                self.qth_xia_lu_xiang_feng.get_param(_checked_hwnd_list)
                self.qth_xia_lu_xiang_feng.start()
            elif _widget_radio_enum == TaskEnum.lingxiao_city:
                """
                凌霄城单人挑战
                战斗会把前台一直占着，只允许一个窗口，多开会互相抢焦点
                """
                if not _need_single_window("凌霄城挑战"):
                    return False
                self.qth_lingxiao_city.get_param(_checked_hwnd_list[0])
                self.qth_lingxiao_city.start()
            elif _widget_radio_enum == TaskEnum.auto_skill:
                """
                自动释放技能
                """
                self.qth_auto_skill.get_param(_checked_hwnd_list)
                self.qth_auto_skill.start()
            elif _widget_radio_enum == TaskEnum.auto_clicker:
                """
                鼠标连点
                """
                self.qth_auto_clicker.get_param(_checked_hwnd_list)
                self.qth_auto_clicker.start()
            elif _widget_radio_enum == TaskEnum.drink_wine:
                """
                自动喝酒(练酒量)：和开包拾取一样支持勾选的多个窗口轮流处理
                """
                self.qth_drink_wine.get_param(_checked_hwnd_list)
                self.qth_drink_wine.start()

            # 启用鼠标中键的全局监听
            self.toggle_global_mouse_monitoring(True)
            self.log_print("提示：随时可按鼠标中键（或点「停止」按钮）停止当前任务")
        except Exception as exc:
            import traceback
            return self._start_failure(f"「{_widget_radio_enum.value}」启动失败：{exc}",
                                       traceback.format_exc(limit=3))
        return None

    def _stop_run_task(self):
        """
        把所有任务线程都标记为"停止"。

        每个线程的停止开关名字不一样（stop_stak / stop_execute_init / working /
        TruckCarTaskQth_working），所以只能逐个点名。**新增任务务必在这里补一行**，
        否则界面上点"停止执行"对它无效。
        """
        self.qth_dance.stop_stak()  # 团练授业，绿色的上下左右
        self.qth_cap_pic.stop_execute_init()  # 截图
        self.qht_open_gift.stop_execute_init()  # 9点开卡
        self.qth_map_get.stop_execute_init()  # 地图采集
        self.qht_my_fight.stop_execute_init()  # 我的战斗
        self.qth_market.stop_execute_init()  # 世界竞拍
        self.qth_skill_dance.stop_execute_init()  # 每日演练(跟随NPC出招)
        self.qth_farmer_picking_crops.stop_execute_init()  # 自动种地
        self.qth_change_2_book.stop_stak()
        self.qth_get_all_goods.stop_execute_init()
        self.qth_open_bag.stop_execute_init()
        self.qth_xia_lu_xiang_feng.stop_execute_init()
        self.qth_auto_skill.stop_execute_init()
        self.qth_auto_clicker.stop_execute_init()
        self.qth_drink_wine.stop_execute_init()
        self.qth_lingxiao_city.stop_execute_init()
        # 押镖：两个线程用各自的标志位。原来只在关闭窗口时停，界面上点"停止执行"
        # 停不下来，任务会一直跑到自然结束
        self.qth_truck_find.set_close()  # 接镖/开车
        self.qth_truck_fight_monster.working = False  # 打怪

    def _update_task_run_status(self, task_status: bool):
        """
        更新任务执行状态：按钮文案带任务名，运行中为红色「停止：任务名」，状态栏显示任务与耗时。
        :return:
        """
        global _run_task_status
        btn = self.windows_get.push_button_run_windows
        if task_status:
            _run_task_status = True  # 执行状态更新为 进行中
            _name = self._active_task_name or self.task_tab_windows.selected_task_name()
            self._active_task_name = _name
            btn.setText(f"停止：{_name}")
            btn.setEnabled(True)
            btn.setObjectName("stopButton")
            self._restyle_button(btn)
            self.status_bar.set_running_task(_name)
            self.task_tab_windows.update_radio_enable(False)  # 将所有任务选项禁用
        else:
            _run_task_status = False  # 执行状态更新为 未开始
            self._active_task_name = ""
            self.status_bar.set_running_task("")
            self.task_tab_windows.update_radio_enable(True)  # 将所有任务按钮 启用
            self._refresh_run_button_state()

    def truck_task_func_switch(self, step: int):
        """
        押镖的切换方法
        :param step: 1 是扫描打怪。
                     2 是重新查找 镖车并开车,
                     3: 打怪中，暂时查找车辆，
                     4：打怪结束，重新查找车辆
        """
        # 前面已经做了判断，只能有一个窗口执行，所以这里直接获取
        windows_handle: int = self._get_windows_hwnd_list()[0]
        if step == 1:
            # self.print_logs("开启线程:等待劫镖NPC...")
            if not self.qth_truck_fight_monster.isRunning():
                self.qth_truck_fight_monster.get_param(windows_handle, True)
                self.qth_truck_fight_monster.start()
        elif step == 2:
            # self.print_logs("开启线程:查找镖车...")
            pass
        elif step == 3:
            # self.print_logs("开启线程:保持镖车在屏幕中心...")
            pass
        elif step == 4:
            # self.print_logs("关闭线程:保持镖车在屏幕中心...")
            pass
        elif step == 5:
            # self.print_logs("关闭线程:查找镖车...")
            pass
        elif step == 0:
            """
            如果是其他值，一般是 0，就表示结束
            """
            # self.print_logs("本次押镖结束,即将关闭所有线程")
            self.qth_truck_fight_monster.get_param(windows_handle, False)  # 停止打怪
