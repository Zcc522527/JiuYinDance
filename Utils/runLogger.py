# coding: utf-8
"""
运行日志：把界面上的日志同步写入文件，方便排查问题

日志目录固定在用户目录下(%LOCALAPPDATA%/JiuYinDance/logs)，
避免程序装在 Program Files 等受限目录时写不进去。
"""
import os
import threading
import time
from datetime import datetime

_LOCK = threading.Lock()
_MAX_KEEP_DAYS = 7


def get_log_dir() -> str:
    """日志目录"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "JiuYinDance", "logs")


def get_log_file() -> str:
    """当天的日志文件路径"""
    return os.path.join(get_log_dir(), f"run_{datetime.now().strftime('%Y%m%d')}.log")


def _clean_old_logs():
    """只保留最近几天的日志"""
    try:
        log_dir = get_log_dir()
        if not os.path.isdir(log_dir):
            return
        files = sorted(os.listdir(log_dir))
        for name in files[:-_MAX_KEEP_DAYS]:
            try:
                os.remove(os.path.join(log_dir, name))
            except Exception:
                pass
    except Exception:
        pass


def write_log(text: str):
    """写一条日志"""
    try:
        log_dir = get_log_dir()
        os.makedirs(log_dir, exist_ok=True)
        line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {text}"
        with _LOCK:
            with open(get_log_file(), "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        pass


def start_session():
    """每次启动写一条分隔，并清理旧日志"""
    try:
        os.makedirs(get_log_dir(), exist_ok=True)
        with _LOCK:
            with open(get_log_file(), "a", encoding="utf-8") as f:
                f.write(f"\n===== 程序启动 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        _clean_old_logs()
    except Exception:
        pass


if __name__ == '__main__':
    print(get_log_file())
