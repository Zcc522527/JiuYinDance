"""
凌霄城单人挑战 —— 任务线程

单窗口任务：这个玩法是"一个人打一队 BOSS"，多开没有收益，而且战斗要一直占前台，
所以只接受一个游戏窗口。

流程:
    等武师对话框打开 → 读十个门派徽记 + "已挑战过"标记 → 按配置顺序挑出本周没打的
    → 逐个势力: 选徽记 / 我要挑战 / 技艺比拼 / 逐关战斗 / 结算领奖 / 退出
    → 全部跑完或次数用尽后收尾

为什么不做全自动跑图:
    凌霄城武师在固定坐标，跑图属于另一套 T 点/寻路系统，混进来会让出错点变多。
    这里只负责"对话框已经打开之后"的全部动作，用户把角色跑到武师处点开对话即可。
"""
import time

from PySide6.QtCore import QThread, Signal, QMutex

from DeskFunc.TaskBussinese.findLingXiaoCity import LingXiaoCity
from Utils.loadResources import get_lingxiao_city_setting


class LingXiaoCityQth(QThread):
    """凌霄城单人挑战线程"""

    sin_out = Signal(str)
    status_bar = Signal(int)
    sin_run_status = Signal(bool)

    # 第一次等用户跑到武师并打开对话的最长时间(秒)
    FIRST_DIALOG_WAIT: float = 120.0
    # 每打完一个势力，等回到凌霄城并重新打开对话的时间(秒)
    NEXT_DIALOG_WAIT: float = 90.0
    # 连续多少个势力失败就停手，避免在识别不到的情况下反复点
    MAX_CONSECUTIVE_FAIL: int = 2

    def __init__(self):
        super().__init__()
        self.working = True
        self.mutex = QMutex()
        self._hwnd = None
        self.task_opt = LingXiaoCity(log_callback=self.sin_out.emit)
        self._done_count: int = 0

    def stop_execute_init(self):
        """通知线程停止"""
        self.working = False

    def get_param(self, hwnd: int):
        """初始化窗口句柄"""
        self.working = True
        self._hwnd = hwnd
        self._done_count = 0

    def _should_continue(self) -> bool:
        return bool(self.working)

    def _report_result(self, sect_name: str, result: str) -> None:
        """把一个势力的执行结果转成日志和计数"""
        if result == "done":
            self._done_count += 1
            self.status_bar.emit(self._done_count)
            self.sin_out.emit(f"窗口:{self._hwnd} 【{sect_name}】挑战完成（本次已完成 {self._done_count} 个势力）")
        elif result == "done_before":
            self.sin_out.emit(f"窗口:{self._hwnd} 【{sect_name}】本周已挑战过，跳过")
        elif result == "no_points":
            self.sin_out.emit(f"窗口:{self._hwnd} 挑战次数/挑战点不足，本次挑战结束")
        elif result == "timeout":
            self.sin_out.emit(f"窗口:{self._hwnd} 【{sect_name}】战斗超时，已按当前进度结算")
        elif result == "failed":
            self.sin_out.emit(f"窗口:{self._hwnd} 【{sect_name}】执行失败")
        elif result == "stopped":
            self.sin_out.emit(f"窗口:{self._hwnd} 已停止")

    def run(self):
        self.mutex.lock()
        self.sin_run_status.emit(True)
        try:
            self._run_task()
        except Exception as error:
            self.sin_out.emit(f"凌霄城任务异常终止：{error}")
        finally:
            # 不管怎么结束，都要把幽灵键鼠的延时恢复成默认值
            self.task_opt.restore_driver()
            self.sin_out.emit("凌霄城结束")
            self.sin_run_status.emit(False)
            self.mutex.unlock()

    def _run_task(self):
        setting = get_lingxiao_city_setting()
        self.task_opt.click_before_delay = float(setting.get("click_before_delay", 0.05))
        self.task_opt.click_after_delay = float(setting.get("click_after_delay", 0.15))
        _poll = float(setting.get("poll_interval", 0.5))

        # 素材检查：报名类素材 + 战斗类素材缺一不可，缺图时直接说清楚缺什么
        if not self.task_opt.available or not self.task_opt.combat_available:
            _missing = "、".join(self.task_opt.missing_pics) or "未知"
            self.sin_out.emit(f"凌霄城功能不可用，缺失素材：{_missing}")
            self.sin_out.emit("请把模板图放到 Resources/ImageTemplate/PicLingXiao/ 后重启程序")
            return

        if self._hwnd is None:
            self.sin_out.emit("凌霄城：没有拿到游戏窗口句柄")
            return

        self.task_opt.prepare_driver()
        self.sin_out.emit(f"窗口:{self._hwnd} 凌霄城挑战已启动，档位:【{setting.get('preset', '标准')}】"
                          f"（每周每个势力限一次，共十大门派）")
        self.sin_out.emit("提示：请把角色跑到凌霄城武师(631,13)处并点开对话，任务会自动接着跑")

        # 1) 等第一次对话
        _probe = self.task_opt.wait_dialog(self._hwnd, self.FIRST_DIALOG_WAIT,
                                           self._should_continue, _poll)
        if not self.working:
            return
        if not _probe.get("dialog"):
            self.sin_out.emit("凌霄城：等待武师对话框超时。请点开凌霄城武师的对话后重新启动任务。")
            return

        # 2) 组织本次要打的势力列表
        _visible = [item["key"] for item in _probe["sects"]]
        _done_now = {item["key"] for item in _probe["sects"] if item["done"]}
        _order = [key for key in setting.get("sect_order", []) if key in _visible]
        _todo = [key for key in _order if key not in _done_now]
        if not _todo:
            self.sin_out.emit("凌霄城：当前列表里的势力本周都已完成，没有可挑战的目标")
            return

        _max_sect = int(setting.get("max_sect", 0) or 0)
        if _max_sect > 0:
            _todo = _todo[:_max_sect]

        _names = [self.task_opt.sect_names.get(key, key) for key in _todo]
        self.sin_out.emit(f"凌霄城：本次计划挑战 {len(_todo)} 个势力 -> {'、'.join(_names)}")

        # 3) 逐个势力执行
        _consecutive_fail = 0
        for _index, _key in enumerate(_todo):
            if not self.working:
                break
            _sect_name = self.task_opt.sect_names.get(_key, _key)

            # 除第一个势力外，结算后要等回到凌霄城并重新打开对话
            if _index > 0:
                self.sin_out.emit(f"凌霄城：等待【{_sect_name}】的对话界面（结算后请确认角色已回到凌霄城）")
                _next = self.task_opt.wait_dialog(self._hwnd, self.NEXT_DIALOG_WAIT,
                                                  self._should_continue, _poll)
                if not self.working:
                    break
                if not _next.get("dialog"):
                    self.sin_out.emit("凌霄城：等待对话超时，本次挑战结束")
                    break

            _result = self.task_opt.run_one_sect(self._hwnd, _key, setting,
                                                 should_continue=self._should_continue,
                                                 on_stage=lambda stage, _n=_sect_name:
                                                 self.sin_out.emit(f"窗口:{self._hwnd} 【{_n}】已通过第 {stage} 关"))
            self._report_result(_sect_name, _result)

            if _result == "stopped":
                break
            if _result == "no_points":
                break
            if _result in ("failed", "timeout"):
                _consecutive_fail += 1
                if _consecutive_fail >= self.MAX_CONSECUTIVE_FAIL:
                    self.sin_out.emit(f"凌霄城：连续 {_consecutive_fail} 个势力失败，"
                                      f"建议用「工具 → 素材工具（截模板 / 测匹配）」补全后重启再试")
                    break
            else:
                _consecutive_fail = 0

            if not self.working:
                break
            time.sleep(float(setting.get("step_delay", 0.4)))

        if self._done_count > 0:
            self.sin_out.emit(f"凌霄城：本次共完成 {self._done_count} 个势力挑战")
