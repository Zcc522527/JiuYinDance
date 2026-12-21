import configparser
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
from Utils.version import APP_TITLE, UPDATE_NOTES_TEXT


class MenuUI(QtWidgets.QMenuBar):
    def __init__(self):
        super().__init__()
        self._world_market_window = None

        config_menu = QtWidgets.QMenu("&配置", self)
        settings_menu = QtWidgets.QMenu("&设置", self)
        tools_menu = QtWidgets.QMenu("&工具", self)
        about_menu = QtWidgets.QMenu("&帮助", self)

        self.addMenu(config_menu)
        self.addMenu(settings_menu)
        self.addMenu(tools_menu)
        self.addMenu(about_menu)

        # ---------------- 配置：环境类入口 ----------------
        action_open_resource_dir = QtGui.QAction("资源目录（打开文件夹）", self)
        config_menu.addAction(action_open_resource_dir)
        action_open_resource_dir.triggered.connect(self.open_resource_dir)

        config_menu.addSeparator()

        action_edit_map_goods_point_list = QtGui.QAction("采集路线…", self)
        config_menu.addAction(action_edit_map_goods_point_list)
        action_edit_map_goods_point_list.triggered.connect(self.open_map_goods_point)

        action_edit_lucky_money_speed = QtGui.QAction("兑换速度…", self)
        config_menu.addAction(action_edit_lucky_money_speed)
        action_edit_lucky_money_speed.triggered.connect(self.open_lucky_money_speed_setting)

        self.action_dpi_mode = QtGui.QAction("界面缩放模式…", self)
        config_menu.addAction(self.action_dpi_mode)
        self.action_dpi_mode.triggered.connect(self.toggle_dpi_mode)
        self._refresh_dpi_action_text()

        # ---------------- 设置：按任务名收拢在一处 ----------------
        to_settings = [
            ("每日演练技能编辑", lambda: self.open_skill_setting("演练套路")),
            ("押镖技能编辑（打怪套路）", lambda: self.open_skill_setting("打怪套路")),
            ("开包拾取设置", self.open_open_bag_pickup_setting),
            ("狭路相逢设置", self.open_xia_lu_xiang_feng_setting),
            ("世界竞拍设置", self.open_world_market_setting),
            ("自动技能设置", self.open_auto_skill_setting),
            ("鼠标连点设置", self.open_auto_clicker_setting),
            ("凌霄城挑战设置", self.open_lingxiao_city_setting),
            ("自动喝酒设置", self.open_drink_wine_setting),
        ]
        for _title, _handler in to_settings:
            _action = QtGui.QAction(_title, self)
            settings_menu.addAction(_action)
            _action.triggered.connect(_handler)

        # ---------------- 工具：非设置类工具 ----------------
        action_template_tool = QtGui.QAction("素材工具（截模板 / 测匹配）", self)
        tools_menu.addAction(action_template_tool)
        action_template_tool.triggered.connect(self.open_template_tool)

        action_open_log_dir = QtGui.QAction("打开运行日志目录", self)
        tools_menu.addAction(action_open_log_dir)
        action_open_log_dir.triggered.connect(self.open_log_dir)

        action_clean_screen = QtGui.QAction("清理截图缓存（3 天前）", self)
        tools_menu.addAction(action_clean_screen)
        action_clean_screen.triggered.connect(self.clean_screen_pic_cache)

        # ---------------- 帮助 ----------------
        action_func_detail = QtGui.QAction("功能说明", self)
        about_menu.addAction(action_func_detail)
        action_func_detail.triggered.connect(self.open_func_detail_widget)

        action_update_notes = QtGui.QAction("更新日志", self)
        about_menu.addAction(action_update_notes)
        action_update_notes.triggered.connect(self.open_update_notes)

        action_open_url = QtGui.QAction("访问项目", self)
        about_menu.addAction(action_open_url)
        action_open_url.triggered.connect(self.open_url_project)

        action_open_url_get_fore_ground_window_fail = QtGui.QAction("修复窗口激活失败", self)
        about_menu.addAction(action_open_url_get_fore_ground_window_fail)
        action_open_url_get_fore_ground_window_fail.triggered.connect(self.open_url_get_fore_ground_window_fail)

        action_func_download_zip = QtGui.QAction("获取更新", self)
        about_menu.addAction(action_func_download_zip)
        action_func_download_zip.triggered.connect(self.open_func_download_widget)

    # ------------------------------------------------------------------ 工具函数

    @staticmethod
    def _resource_dir() -> str:
        for candidate in (os.path.join(os.getcwd(), "_internal", "Resources"),
                          os.path.join(os.getcwd(), "Resources"),
                          os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Resources")):
            if os.path.isdir(candidate):
                return candidate
        return os.getcwd()

    def open_resource_dir(self):
        """打开资源文件夹（不再弹一个选完没反应的打开文件框）"""
        path = self._resource_dir()
        try:
            os.startfile(path)
        except Exception:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))

    def _read_dpi_mode(self) -> int:
        config = configparser.ConfigParser(interpolation=None)
        try:
            if os.path.exists("app_config.ini"):
                config.read("app_config.ini", encoding="utf-8")
                return config.getint("display", "dpi_mode", fallback=0)
        except Exception:
            pass
        return 0

    def _write_dpi_mode(self, mode: int):
        config = configparser.ConfigParser(interpolation=None)
        if os.path.exists("app_config.ini"):
            try:
                config.read("app_config.ini", encoding="utf-8")
            except Exception:
                pass
        if not config.has_section("display"):
            config.add_section("display")
        config.set("display", "dpi_mode", str(int(mode)))
        with open("app_config.ini", "w", encoding="utf-8") as f:
            config.write(f)

    def _refresh_dpi_action_text(self):
        mode = self._read_dpi_mode()
        self.action_dpi_mode.setText(f"界面缩放模式：当前 {'极致模式' if mode == 2 else '经典模式'}（点击切换）")

    def toggle_dpi_mode(self):
        """不重启程序也能切换 DPI 模式（写入 app_config.ini，下次启动生效）"""
        current = self._read_dpi_mode()
        target = 0 if current == 2 else 2
        target_name = "经典模式" if target == 0 else "极致模式（不推荐，鼠标相关功能可能失效）"
        answer = QtWidgets.QMessageBox.question(
            self, "界面缩放模式",
            f"当前为 {'极致模式' if current == 2 else '经典模式'}。\n\n"
            f"切换为【{target_name}】？\n"
            "需要与游戏「游戏设置 → 游戏窗口缩放设置」保持一致；写入 app_config.ini，重启程序后生效。",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
            QtWidgets.QMessageBox.StandardButton.No)
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            self._write_dpi_mode(target)
            self._refresh_dpi_action_text()
            QtWidgets.QMessageBox.information(self, "界面缩放模式", "已保存，重启程序后生效。")
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "界面缩放模式", f"保存失败：{exc}")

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
        """打开运行日志所在目录"""
        try:
            from Utils.runLogger import get_log_dir, get_log_file
            log_dir = get_log_dir()
            os.makedirs(log_dir, exist_ok=True)
            try:
                os.startfile(log_dir)
            except Exception:
                subprocess.Popen(["explorer", log_dir])
            return log_dir, get_log_file()
        except Exception:
            return None, None

    @staticmethod
    def open_url_get_fore_ground_window_fail():
        """激活窗口失败"""
        config_file: str = os.path.join('.', '_internal', 'Resources', 'fixSwitchWindowsFail.bat')
        if not os.path.exists(config_file):
            config_file = os.path.join(".", "Resources", "fixSwitchWindowsFail.bat")
        if os.path.exists(config_file):
            subprocess.run(config_file, shell=False)
        else:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://blog.csdn.net/qq_26013403/article/details/129122971"))

    @staticmethod
    def open_url_project():
        QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://github.com/moonlessdark/JiuYinDance"))

    @staticmethod
    def open_func_download_widget():
        QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://pan.baidu.com/s/1RvCMqy9E6AkuDr5WxmSLcg?pwd=n69x"))

    def open_func_detail_widget(self):
        """打开功能说明"""
        new_windows = MarkdownViewer(self, title="功能说明")
        new_windows.show()

    def open_update_notes(self):
        """打开更新日志"""
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle(f"{APP_TITLE} - 更新日志")
        dialog.resize(640, 520)
        browser = QtWidgets.QTextBrowser(dialog)
        browser.setPlainText(UPDATE_NOTES_TEXT)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(browser)
        dialog.exec()

    def open_map_goods_point(self):
        """打开设置地图采集坐标"""
        dialog_map_liene = MapPointTable(self)
        if not dialog_map_liene.isVisible():
            dialog_map_liene.setVisible(True)
            dialog_map_liene.load_map_goods_point_table()

    def open_skill_setting(self, skill_group_name: str = "打怪套路"):
        """打开技能编辑"""
        _skill = SkillSetting(self)
        if not _skill.isVisible():
            _skill.show()
            _skill.load_skill_table(skill_group_name)

    def open_lucky_money_speed_setting(self):
        _dialog = LuckyMoneySpeedSetting(self)
        _dialog.exec()

    def open_open_bag_pickup_setting(self):
        _dialog = OpenBagPickupSetting(self)
        _dialog.exec()

    def open_xia_lu_xiang_feng_setting(self):
        _dialog = XiaLuXiangFengSetting(self)
        _dialog.exec()

    def open_world_market_setting(self):
        """世界竞拍价格表（单例窗口，避免重复打开多个）"""
        from DeskPage.worldMarket import AutoWorldMarket
        if self._world_market_window is None:
            self._world_market_window = AutoWorldMarket()
        try:
            self._world_market_window.load_product_price()
        except Exception:
            pass
        self._world_market_window.show()
        self._world_market_window.raise_()
        self._world_market_window.activateWindow()

    def open_auto_skill_setting(self):
        from DeskPage.autoSkillSettingDialog import AutoSkillSetting
        _dialog = AutoSkillSetting(self)
        _dialog.exec()

    def open_auto_clicker_setting(self):
        from DeskPage.autoClickerSettingDialog import AutoClickerSetting
        _dialog = AutoClickerSetting(self)
        _dialog.exec()

    def open_lingxiao_city_setting(self):
        from DeskPage.lingxiaoCitySettingDialog import LingXiaoCitySetting
        _dialog = LingXiaoCitySetting(self)
        _dialog.exec()

    def open_drink_wine_setting(self):
        from DeskPage.drinkWineSettingDialog import DrinkWineSetting
        _dialog = DrinkWineSetting(self)
        _dialog.exec()

    def open_template_tool(self):
        _dialog = TemplateToolDialog(self)
        _dialog.exec()
