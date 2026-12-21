import threading

from PySide6.QtCore import QThread, Signal
from pynput import mouse


class GlobalMouseListener(QThread):
    middle_clicked = Signal()  # 信号，当检测到中键点击时发出

    def __init__(self):
        super().__init__()
        self.listener = None
        self._stopping = threading.Event()

    def run(self):
        # 已经要求停止就直接退出：避免"刚启动就被停"时线程永久卡在 join 里
        if self._stopping.is_set():
            return
        self.listener = mouse.Listener(on_click=self.on_click)
        self.listener.start()
        if self._stopping.is_set():
            self.listener.stop()
        self.listener.join()

    def on_click(self, x, y, button, pressed):
        if button == mouse.Button.middle and pressed:
            self.middle_clicked.emit()  # 发出信号

    def stop(self):
        self._stopping.set()
        if self.listener:
            self.listener.stop()
