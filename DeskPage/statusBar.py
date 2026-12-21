from PySide6 import QtWidgets, QtCore
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QProgressBar


class StatusBarProcess(QtWidgets.QStatusBar):
    """
    底部状态栏：
    左侧当前时间，中间进度条（任务运行时显示），右侧显示正在执行的任务名与已运行时间，
    空闲时显示上一次任务的执行次数。
    """
    def __init__(self):
        super().__init__()

        # 左侧区域
        self.status_bar_label_left = QtWidgets.QLabel(QtCore.QTime.currentTime().toString('HH:mm:ss'))
        self.progress_time = QtCore.QTimer(self)
        self.progress_time.timeout.connect(self.update_time)
        self.progress_time.start(1000)  # 1000 毫秒 = 1 秒

        self.addWidget(self.status_bar_label_left, stretch=1)

        # 加载一个进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setInvertedAppearance(False)
        self.progress_bar.setOrientation(QtCore.Qt.Orientation.Horizontal)
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(0)
        self.progress_bar.setFixedHeight(15)
        self.progress_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_bar.setStyleSheet("QProgressBar::chunk { background-color: #05B8CC; }")
        self.addWidget(self.progress_bar, stretch=2)

        # 右侧区域
        self.status_bar_label_right = QtWidgets.QLabel()
        self.status_bar_label_right.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.addWidget(self.status_bar_label_right, stretch=2)

        self._task_name: str = ""
        self._executed_count: int = 0
        self._elapsed = QtCore.QElapsedTimer()
        self._elapsed_timer = QtCore.QTimer(self)
        self._elapsed_timer.timeout.connect(self._refresh_right_text)
        self._executed_count = 0
        self._refresh_right_text()

        self.setContentsMargins(8, 0, 0, 0)

    def update_time(self):
        current_time = QtCore.QTime.currentTime().toString('HH:mm:ss')
        self.status_bar_label_left.setText(current_time)

    def _refresh_right_text(self):
        if self._task_name:
            _sec = max(0, int(self._elapsed.elapsed() // 1000)) if self._elapsed.isValid() else 0
            # 紧凑写法：最长任务名「挑战点兑换书页」在 340 宽下也能连同计时完整显示
            self.status_bar_label_right.setText(
                f"▶ {self._task_name}  {_sec // 60:02d}:{_sec % 60:02d}")
            self.status_bar_label_right.setToolTip(
                f"正在执行：{self._task_name}，已执行 {self._executed_count} 次")
        else:
            self.status_bar_label_right.setText(f"已执行 {self._executed_count} 次")
            self.status_bar_label_right.setToolTip("")

    def update_execute_num(self, e_num: int):
        """
        更新当前任务的执行/识别次数
        :param e_num: 执行次数
        :return:
        """
        self._executed_count = int(e_num)
        self._refresh_right_text()

    def set_running_task(self, task_name: str):
        """开始执行时显示任务名与耗时；传空串表示任务结束。"""
        self._task_name = task_name or ""
        if self._task_name:
            self._executed_count = 0
            self._elapsed.start()
            self._elapsed_timer.start(1000)
            self.progress_bar.setVisible(True)
        else:
            self._elapsed_timer.stop()
            self._elapsed.invalidate()
            self.progress_bar.setVisible(False)
        self._refresh_right_text()

    def run_status(self, status: bool):
        """
        启动状态栏底部的进度条
        :param status:
        :return:
        """
        self.progress_bar.setVisible(bool(status))
