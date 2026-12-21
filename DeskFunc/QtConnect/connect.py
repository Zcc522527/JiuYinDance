import time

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

    def closeEvent(self, event):
        """
        关闭窗口前先停掉全局监听与所有任务线程,避免线程运行中被销毁导致
        进程崩溃(触发Windows错误报告,整机卡顿一下)。线程全部退出后再关闭设备。
        """
        try:
            # 1.停止全局鼠标监听
            self.toggle_global_mouse_monitoring(False)

            # 2.通知所有任务线程停止（押镖也在 _stop_run_task 里一起停）
            self._stop_run_task()

            # 3.等待正在运行的线程退出(单个最多3秒,防止销毁运行中的线程)
            for _th in self._all_task_threads():
                if _th.isRunning():
                    _th.wait(3000)

            # 4.关闭幽灵键鼠设备
            try:
                if GetGhostDriver.dll is not None:
                    SetGhostBoards().close_device()
            except Exception:
                pass
        except Exception:
            pass
        event.accept()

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
                self.log_print("幽灵键鼠加载成功。\n如有疑问，请查看“帮助”-“功能说明”\n")
                SetGhostMouse().set_mouse_movement_speed(8)  # 初始化鼠标移动速度
                return True
            else:
                self.log_print("未检测到usb设备,请检查后重试\n")
        else:
            self.log_print("幽灵键鼠驱动加载失败,请确认是否缺失了驱动文件,请检查后重试\n")
        self.windows_get.push_button_run_windows.setEnabled(False)  # 未检测到驱动，把执行按钮禁用掉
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

    def _init_game_windows_hwnd(self):
        """
        检查一下游戏窗口
        :return:
        """
        global _windows_hwnd_save

        def __save_dict(hwnd_list: list):
            """
            将获取到的窗口句柄放入全局变量中方便调用
            :param hwnd_list:
            :return:
            """
            _windows_hwnd_save.clear()
            for index_h in range(len(hwnd_list)):
                _windows_hwnd_save[f"窗口:{index_h+1}"] = hwnd_list[index_h]

        _windows_list: list = WindowsHandle().get_windows_handle()
        if len(_windows_list) == 0:
            self.log_print("未找到窗口...")
            self.windows_get.push_button_run_windows.setEnabled(False)  # 未检测到驱动，把执行按钮禁用掉
            self.windows_get.push_button_test_windows.setEnabled(False)
        else:
            self.windows_get.push_button_test_windows.setEnabled(True)
            self.windows_get.push_button_run_windows.setEnabled(True)  # 未检测到驱动，把执行按钮禁用掉
            __save_dict(_windows_list)
            self.windows_get.get_windows(_windows_hwnd_save.keys())

    def _get_windows_hwnd_list(self) -> list:
        """
        获取当前窗口有哪些窗口句柄被勾选了
        :return:
        """
        _checked_hwnd_list: list = self.windows_get.get_windows_checked()
        xx_hwnd_list: list = [_windows_hwnd_save.get(h) for h in _checked_hwnd_list]
        return xx_hwnd_list

    def test_hwnd(self):
        """
        检测窗口是否存在
        :return:
        """
        _checked_hwnd_list: list = self._get_windows_hwnd_list()
        if len(_checked_hwnd_list) == 0:
            self.log_print("未勾选窗口...")
            return None
        for hwnd in _checked_hwnd_list:
            if WindowsCapture().windows_handle_visible(hwnd):
                WindowsHandle().activate_windows(hwnd)
                time.sleep(0.2)
                self.log_print(f"窗口 {hwnd} 已激活")
                time.sleep(1)
            else:
                self.log_print(f"{hwnd} 未显示，请检查")
        return None

    def run_task(self):
        """
        执行任务
        :return:
        """
        global _run_task_status

        _checked_hwnd_list: list = self._get_windows_hwnd_list()
        if len(_checked_hwnd_list) == 0:
            self.log_print("请勾选需要执行的窗口")
            return False
        # 获取一下当前勾选了哪个任务
        _widget_radio_enum: TaskEnum = self.task_tab_windows.get_task_active()
        if not _run_task_status:
            self.log_clear()
            self.log_print(f"任务 {_widget_radio_enum.value} 开始执行...")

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
                if len(_checked_hwnd_list) > 1:
                    self.log_print("地图采集暂时只支持一个游戏窗口，请去掉不需要的窗口")
                    return None
                _map_point_list: list = get_map_goods_point_list_by_selected()
                _line_map_name: str = self.task_tab_windows.task_life_work.combo_box_goods_point_selected.currentText()
                if len(_map_point_list) == 0:
                    self.log_print(f"路线 {_line_map_name} 没有坐标,请重写选择路线")
                    return None
                self.qth_map_get.get_param(windows_handle=_checked_hwnd_list[0], map_goods_point_list=_map_point_list)
                self.qth_map_get.start()
            elif _widget_radio_enum == TaskEnum.express_transportation:
                """
                押镖
                """
                if len(_checked_hwnd_list) > 1:
                    self.log_print("暂时只支持控制一个游戏窗口!")
                    return None
                _truck_car_sum: int = int(self.task_tab_windows.task_activity.input_line_express_transportation.text())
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
                if len(_checked_hwnd_list) > 1:
                    self.log_print("暂时只支持控制一个游戏窗口!")
                    return None
                # 获取一下表格中的价格
                _product: list = self.task_tab_windows.task_other.widget_world_market.get_table_content()
                _scan_product_num: int = int(self.task_tab_windows.task_other.widget_world_market.scan_product_num_select.currentText())
                self.qth_market.get_param(_checked_hwnd_list[0], product_price_list=_product, scan_product_num=_scan_product_num)
                self.qth_market.start()
            elif _widget_radio_enum == TaskEnum.day_study_skill:
                """
                每日演练
                """
                if len(_checked_hwnd_list) > 1:
                    self.log_print("暂时只支持控制一个游戏窗口!")
                    return None
                self.qth_skill_dance.get_param(_checked_hwnd_list)
                self.qth_skill_dance.start()
            elif _widget_radio_enum == TaskEnum.farmer_task:
                """
                农夫任务
                """
                if len(_checked_hwnd_list) > 1:
                    self.log_print("暂时只支持控制一个游戏窗口!")
                    return None
                _scan_product_num: int = (self.task_tab_windows.task_life_work.input_line_farmer_number.value())
                self.qth_farmer_picking_crops.get_param(_checked_hwnd_list[0], _scan_product_num)
                self.qth_farmer_picking_crops.start()
            elif _widget_radio_enum == TaskEnum.challenge_point_2_book:
                if len(_checked_hwnd_list) > 1:
                    self.log_print("暂时只支持控制一个游戏窗口!")
                    return None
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
                if len(_checked_hwnd_list) != 1:
                    self.log_print("凌霄城挑战只支持单个游戏窗口，请只勾选一个窗口")
                    return None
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

        else:
            self.log_print(f"任务 {_widget_radio_enum.value} 停止执行...")
            self.windows_get.push_button_run_windows.setText("停止中...")
            self.windows_get.push_button_run_windows.setEnabled(False)

            # 停止鼠标的全局监听
            self.toggle_global_mouse_monitoring(False)
            self._stop_run_task()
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
        更新任务执行状态
        :return:
        """
        global _run_task_status
        if task_status:
            self.windows_get.push_button_run_windows.setText("停止执行")
            self.windows_get.push_button_run_windows.setEnabled(True)
            self.status_bar.run_status(True)
            _run_task_status = True  # 执行状态更新为 进行中
            self.task_tab_windows.update_radio_enable(False)  # 将所有任务选项禁用
        else:
            self.windows_get.push_button_run_windows.setText("开始执行")
            self.windows_get.push_button_run_windows.setEnabled(True)
            self.status_bar.run_status(False)
            _run_task_status = False  # 执行状态更新为 未开始
            self.task_tab_windows.update_radio_enable(True)  # 将所有任务按钮 启用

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
