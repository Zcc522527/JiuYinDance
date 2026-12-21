import os
import subprocess

from PySide6 import QtWidgets, QtGui, QtCore

from DeskPage.MarkdownViewer import MarkdownViewer
from DeskPage.menu_action_map_point_page import MapPointTable
from DeskPage.skillSettingDialog import SkillSetting
from DeskPage.luckyMoneySettingDialog import LuckyMoneySpeedSetting
from DeskPage.openBagSettingDialog import OpenBagPickupSetting
from DeskPage.xiaLuXiangFengDialog import XiaLuXiangFengSetting
from DeskPage.templateToolDialog import TemplateToolDialog


class MenuUI(QtWidgets.QMenuBar):
    def __init__(self):
        super().__init__()

        file_menu = QtWidgets.QMenu("&配置", self)
        tools_menu = QtWidgets.QMenu("&小工具", self)
        about_menu = QtWidgets.QMenu("&帮助", self)

        self.addMenu(file_menu)
        self.addMenu(tools_menu)
        self.addMenu(about_menu)

        action_open_config_file = QtGui.QAction("资源目录", self)
        file_menu.addAction(action_open_config_file)
        action_open_config_file.triggered.connect(self.open_config_file)

        self.action_edit_skill_list = QtGui.QAction("编辑技能", self)
        file_menu.addAction(self.action_edit_skill_list)
        self.action_edit_skill_list.triggered.connect(self.open_skill_setting)

        action_edit_map_goods_point_list = QtGui.QAction("地图采集", self)
        file_menu.addAction(action_edit_map_goods_point_list)
        action_edit_map_goods_point_list.triggered.connect(self.open_map_goods_point)

        action_edit_lucky_money_speed = QtGui.QAction("兑换速度", self)
        file_menu.addAction(action_edit_lucky_money_speed)
        action_edit_lucky_money_speed.triggered.connect(self.open_lucky_money_speed_setting)

        action_open_url = QtGui.QAction("访问项目", self)
        about_menu.addAction(action_open_url)
        action_open_url.triggered.connect(self.open_url_project)

        action_open_url_get_fore_ground_window_fail = QtGui.QAction("修复窗口激活失败", self)
        about_menu.addAction(action_open_url_get_fore_ground_window_fail)
        action_open_url_get_fore_ground_window_fail.triggered.connect(self.open_url_get_fore_ground_window_fail)

        action_func_detail = QtGui.QAction("功能说明", self)
        about_menu.addAction(action_func_detail)
        action_func_detail.triggered.connect(self.open_func_detail_widget)

        action_func_download_zip = QtGui.QAction("获取更新", self)
        about_menu.addAction(action_func_download_zip)
        action_func_download_zip.triggered.connect(self.open_func_download_widget)

        action_open_bag_pickup_setting = QtGui.QAction("开包拾取设置", self)
        tools_menu.addAction(action_open_bag_pickup_setting)
        action_open_bag_pickup_setting.triggered.connect(self.open_open_bag_pickup_setting)

        action_xia_lu_xiang_feng_setting = QtGui.QAction("狭路相逢设置", self)
        tools_menu.addAction(action_xia_lu_xiang_feng_setting)
        action_xia_lu_xiang_feng_setting.triggered.connect(self.open_xia_lu_xiang_feng_setting)

        action_auto_skill_setting = QtGui.QAction("自动技能设置", self)
        tools_menu.addAction(action_auto_skill_setting)
        action_auto_skill_setting.triggered.connect(self.open_auto_skill_setting)

        action_auto_clicker_setting = QtGui.QAction("鼠标连点设置", self)
        tools_menu.addAction(action_auto_clicker_setting)
        action_auto_clicker_setting.triggered.connect(self.open_auto_clicker_setting)

        action_drink_wine_setting = QtGui.QAction("喝酒设置", self)
        tools_menu.addAction(action_drink_wine_setting)
        action_drink_wine_setting.triggered.connect(self.open_drink_wine_setting)

        action_open_log_dir = QtGui.QAction("打开运行日志目录", self)
        tools_menu.addAction(action_open_log_dir)
        action_open_log_dir.triggered.connect(self.open_log_dir)

        action_template_tool = QtGui.QAction("素材工具(截模板/测匹配)", self)
        tools_menu.addAction(action_template_tool)
        action_template_tool.triggered.connect(self.open_template_tool)

        action_clean_screen = QtGui.QAction("清理截图缓存", self)
        tools_menu.addAction(action_clean_screen)
        action_clean_screen.triggered.connect(self.clean_screen_pic_cache)

    def clean_screen_pic_cache(self):
        """清理截图缓存（保留最近 3 天），截图目录会越用越大"""
        import time

        base = os.path.join(os.getcwd(), "JiuYinScreenPic")
        if not os.path.isdir(base):
            QtWidgets.QMessageBox.information(self, "清理截图", "没有找到截图目录。")
            return

        keep_seconds = 3 * 24 * 3600
        now = time.time()
        old_files = []
        total = 0
        for dp, _, fs in os.walk(base):
            for f in fs:
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if now - st.st_mtime > keep_seconds:
                    old_files.append(p)
                    total += st.st_size

        if not old_files:
            QtWidgets.QMessageBox.information(self, "清理截图", "最近 3 天的截图缓存不多，无需清理。")
            return

        answer = QtWidgets.QMessageBox.question(
            self, "清理截图",
            f"将删除 {len(old_files)} 个 3 天前的旧截图，约 {total / 1024 / 1024:.0f} MB。\n是否继续？",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return

        removed = 0
        for p in old_files:
            try:
                os.remove(p)
                removed += 1
            except OSError:
                pass
        for dp, _, _ in os.walk(base, topdown=False):
            try:
                if dp != base and not os.listdir(dp):
                    os.rmdir(dp)
            except OSError:
                pass
        QtWidgets.QMessageBox.information(
            self, "清理截图", f"已删除 {removed} 个文件，释放约 {total / 1024 / 1024:.0f} MB。")

    def open_log_dir(self):
        """
        打开运行日志所在目录
        :return:
        """
        import os
        import subprocess

        try:
            from Utils.runLogger import get_log_dir, get_log_file
            log_dir = get_log_dir()
            os.makedirs(log_dir, exist_ok=True)
            subprocess.Popen(["explorer", log_dir])
            return log_dir, get_log_file()
        except Exception:
            return None, None

    def open_config_file(self):
        """
        打开配置文件
        :return:
        """
        config_file: str = '.\\_internal\\Resources\\'
        if not os.path.exists(config_file):  # 如果主目录+小时+分钟这个文件路径不存在的话
            config_file = ".\\Resources\\"
        QtWidgets.QFileDialog.getOpenFileName(self, "资源文件", config_file,
                                              "Text Files (*.yaml;*.bat;*.png;*.ico;*.dll;*.json;*.*)")

    @staticmethod
    def open_url_get_fore_ground_window_fail(self):
        """
        激活窗口失败
        :param self:
        :return:
        """
        config_file: str = '.\\_internal\\Resources\\fixSwitchWindowsFail.bat'
        if not os.path.exists(config_file):
            config_file = ".\\Resources\\fixSwitchWindowsFail.bat"
        if os.path.exists(config_file):
            subprocess.run(config_file, shell=False)
        else:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://blog.csdn.net/qq_26013403/article/details/129122971"))

    @staticmethod
    def open_url_project():
        """
        打开网页
        :return:
        """
        QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://github.com/moonlessdark/JiuYinDance"))

    @staticmethod
    def open_func_download_widget():
        """
        打开网页
        :return:
        """
        QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://pan.baidu.com/s/1RvCMqy9E6AkuDr5WxmSLcg?pwd=n69x"))

    def open_func_detail_widget(self):
        """
        打开功能说明
        """
        new_windows = MarkdownViewer(self)
        new_windows.show()

    def open_map_goods_point(self):
        """
        打开设置地图采集坐标
        """
        dialog_map_liene = MapPointTable(self)
        if not dialog_map_liene.isVisible():
            dialog_map_liene.setVisible(True)
            dialog_map_liene.load_map_goods_point_table()  # 加载一下文件里的内容到表格上

    def open_skill_setting(self):
        """
        打开技能编辑
        :return:
        """
        _skill = SkillSetting(self)
        if not _skill.isVisible():
            _skill.show()
            _skill.load_skill_table()

    def open_lucky_money_speed_setting(self):
        """
        打开兑换速度设置(幸运币兑换)
        :return:
        """
        _dialog = LuckyMoneySpeedSetting(self)
        _dialog.exec()

    def open_open_bag_pickup_setting(self):
        """
        打开自动开包拾取设置
        :return:
        """
        _dialog = OpenBagPickupSetting(self)
        _dialog.exec()

    def open_xia_lu_xiang_feng_setting(self):
        """
        打开狭路相逢设置
        :return:
        """
        _dialog = XiaLuXiangFengSetting(self)
        _dialog.exec()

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

    def open_drink_wine_setting(self):
        """
        打开喝酒设置(自动喝背包里的酒练酒量)
        :return:
        """
        from DeskPage.drinkWineSettingDialog import DrinkWineSetting
        _dialog = DrinkWineSetting(self)
        _dialog.exec()

    def open_template_tool(self):
        """
        打开素材工具(截取模板图/测试匹配度)
        :return:
        """
        _dialog = TemplateToolDialog(self)
        _dialog.exec()

