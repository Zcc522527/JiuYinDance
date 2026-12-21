import random
import time

from PySide6.QtCore import QThread, Signal, QWaitCondition, QMutex

from DeskFunc.TaskBussinese.findChallengePoint2LuckyMoney import ChangePoint2LuckyMoney
from Utils.FindWindowsImage import WindowsCapture, WindowsHandle
from Utils.KeyMouseDriver.GhostSoft.get_driver_v3 import SetGhostMouse
from Utils.loadResources import get_lucky_money_setting

class ChallengePoint2LuckyMoney(QThread):

    sin_out = Signal(str)  # 日志打印
    status_bar = Signal(int)  # 底部状态栏打印,执行了多少次
    sin_run_status = Signal(bool)  # 线程执行状态

    def __init__(self):
        super().__init__()

        self._hwnd: int = 0

        self.windows_cap = WindowsCapture()  # 截图
        self.windows_opt = WindowsHandle()  # 激活窗口
        self.dance_type = None

        self.working = True
        self.cond = QWaitCondition()
        self.mutex = QMutex()

        self.func = ChangePoint2LuckyMoney()

        self._reopen_count: int = 0  # 兑换窗口被点掉后连续自救的次数(每次任务开始时清零)
        self._misclick_count: int = 0  # 本次任务里窗口被连点误关了几次
        self._slowed: bool = False     # 是否已经为误关降过速(每次任务只降一次，避免越跑越慢)

    def __del__(self):
        self.working = False

    def stop_stak(self):
        """
        线程暂停,所有参数重置为null
        :return:
        """
        self.working = False

    def init_task_param(self, hwnd):
        """
        初始化执行参数
        :param hwnd: 需要检测的窗口句柄
        :return:
        """
        self._hwnd = hwnd
        self.working = True
        self._reopen_count = 0
        self._misclick_count = 0
        self._slowed = False

        # 每次开始执行都重新读取"兑换速度"配置,改完设置无需重启程序
        self.speed_setting: dict = get_lucky_money_setting()
        self.func.click_before_delay = self.speed_setting["click_before_delay"]
        self.func.click_after_delay = self.speed_setting["click_after_delay"]
        self.func.instant_move = bool(self.speed_setting.get("instant_move", True))
        # 元素坐标每次开始都重新识别一次,避免窗口位置/分辨率变了还用旧坐标
        self.func.reset_coords()

    def _step_sleep(self):
        """
        每步之间的等待(带轻微随机抖动),时长由"兑换速度"配置决定
        """
        delay: float = self.speed_setting["step_delay"]
        time.sleep(round(random.uniform(delay * 0.7, delay * 1.3), 3))

    def _find_with_retry(self, find_callable, timeout: float = 4.0) -> bool:
        """
        在timeout秒内反复尝试查找。
        高速度档位下元素出现可能稍慢,重试可避免误判为"未找到"。
        :param find_callable: 需要调用的查找方法(参数为窗口句柄)
        :param timeout: 最长重试时间(秒)
        :return: 是否找到
        """
        deadline: float = time.time() + timeout
        while True:
            if not self.working:
                return False
            if find_callable(self._hwnd):
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.05)

    def _dismiss_continue_practice(self, timeout: float = 1.2) -> bool:
        """
        检测并点掉偶发的"继续修炼"弹窗（上游 ced8f73 移植）。
        弹窗会遮挡兑换界面，不处理会导致后续识别失败。
        :return: True-当前没有弹窗遮挡; False-点击失败或超时未消失
        """
        deadline: float = time.time() + timeout
        while self.working:
            if not self.func.find_continue_practice(self._hwnd):
                return True
            self.sin_out.emit(f"窗口:{self._hwnd} 发现“继续修炼”弹窗，已点击继续")
            if time.time() >= deadline:
                return False
            time.sleep(0.2)
        return False

    def _run_fast_round(self, skip_result: bool) -> bool:
        """
        快速通道：直接用上一轮识别到的坐标依次点击,中途不再截图查找。

        注意：最后一步"二次确认"**不在这里盲点**，它必须确认到弹窗才算数，
        由 _confirm_fast_round 单独处理（盲点的话，点空了也一样没反馈）。
        :param skip_result: 是否跳过"可获得的幸运硬币"步骤
        :return: True-一轮点击走完; False-中途失败或任务已停止
        """
        click_order: tuple = self.func.click_order(skip_result)
        for key in click_order:
            if key == self.func.KEY_EXCHANGE_RE_OK:
                continue  # 留到最后"看到弹窗再点"
            if not self.working:
                return False
            # 有缓存坐标就直接点,个别元素没有缓存(如"兑换"按钮本轮没识别到)才回退去查找
            if not self.func.click_or_find(self._hwnd, key):
                return False
            # 这里不再额外 sleep：每次点击自己就带 click_after_delay（等界面响应），
            # 两次点击之间再垫一个 step_delay 纯属白等，5 次点击就是几百毫秒
        return True

    def _confirm_fast_round(self, timeout: float = 1.5) -> str:
        """
        快速通道收尾：二次确认必须"看到弹窗再点"。

        极速档位下点击节奏会快于界面响应：前面几步可能全落空，甚至点到关闭按钮
        把兑换窗口点掉。而"点完 6 下"是没有任何反馈的——原来就是在这里把
        没兑成的轮次报成了"兑换成功"。所以最后一步改成查找+点击：
        **确认框出现过，才是这一轮真正兑成了**。

        2026-12-09 卡住复盘：pic_recycle_box 是"空回收栏"模板，物品放进回收栏后
        就匹配不到；如果是"回收确认框还开着、等着点确定"的状态，旧逻辑会把
        "没有空回收栏 + 没看到二次确认" 当成窗口关闭，进入长时间待命。
        现在多认三个信号：夺魄列表、单"确定"按钮、可获得的幸运硬币；
        并且看到单"确定"按钮时主动补点一次，让卡住的那一轮继续走完。

        :param timeout: 等待确认框出现的最长时间(秒)
        :return: "ok"     确认框出现并已点掉 -> 本轮兑换成功
                 "closed" 确认框没出现、兑换界面所有元素都没了 -> 真关窗/书页不足
                 "retry"  确认框没出现但界面还在 -> 本轮点击落空，重新识别
        """
        # 一次截图同时拿"二次确认按钮"和界面状态：
        # 原来是先 find_exchange_re_ok（截图+匹配）再 probe_after_exchange（又截图+匹配），
        # 失败路径上等于白截两帧，这里合并成一帧
        _deadline: float = time.time() + timeout
        _probe: dict = {"capture_ok": False, "popup": None, "book_page": None,
                        "recycle_box": None, "re_ok": None, "shop_book": None,
                        "exchange_ok": None, "result_preview": None}
        _ok_clicks: int = 0
        _next_ok_click: float = 0.0
        while True:
            _probe = self.func.probe_after_exchange(self._hwnd)
            if not self.working:
                return "retry"
            if _probe.get("capture_ok") and _probe.get("re_ok") is not None:
                # 二次确认框出现了：坐标就是这一帧拿到的，直接点，不用再截一次图去找
                self.func.click_popup(self._hwnd, _probe["re_ok"])
                return "ok"
            if _probe.get("popup") is not None:
                self.func.click_popup(self._hwnd, _probe["popup"])
                if time.time() >= _deadline:
                    break
                time.sleep(0.05)
                continue
            if not _probe.get("capture_ok"):
                if time.time() >= _deadline:
                    break
                time.sleep(0.08)
                continue

            # 回收确认框还开着（物品已放进回收栏，等点单"确定"）：补点一次。
            # 一次 _confirm 调用最多补 3 次、间隔 0.45s，避免极速档一直空点。
            if (self.func.pending_confirm_visible(_probe)
                    and _ok_clicks < 3 and time.time() >= _next_ok_click):
                self.func.click_popup(self._hwnd, _probe["exchange_ok"])
                _ok_clicks += 1
                _next_ok_click = time.time() + 0.45
                if _ok_clicks == 1:
                    self.sin_out.emit(f"窗口:{self._hwnd} 回收确认框还开着，补点一次“确定”")
                continue
            if time.time() >= _deadline:
                break
            time.sleep(0.08)

        # 超时：再看一帧确认，避免单帧抖动（半透明界面受背景影响）误判成关窗
        if (_probe.get("popup") is not None or not _probe.get("capture_ok")
                or self.func.exchange_ui_visible(_probe)):
            return "retry"
        time.sleep(0.25)
        _probe2: dict = self.func.probe_after_exchange(self._hwnd)
        if (_probe2.get("popup") is not None or not _probe2.get("capture_ok")
                or self.func.exchange_ui_visible(_probe2)):
            return "retry"
        # 连续两帧所有兑换界面元素都看不到，才认定整个对话框被关了
        return "closed"

    def _reopen_exchange_window(self) -> bool:
        """
        兑换窗口被点掉后的自救：点一下"夺魄"列表项，把书页页和回收栏重新调出来。

        快速通道按缓存坐标连点，极速档位下有可能点到窗口的关闭按钮。
        这种情况不该直接结束任务——只要 NPC 对话框还开着，点一下列表就能恢复。
        连续恢复 3 次仍未兑成，就认定是挑战点/书页真的不够了，不再重试。

        :return: True-兑换窗口已恢复; False-恢复不了(NPC对话框本身已关闭，或已重试到上限)
        """
        if self._reopen_count >= 3:
            return False
        self._reopen_count += 1
        for _ in range(2):
            if not self.working:
                return False
            self.func.reset_coords()  # 窗口重新打开后元素位置可能变，坐标全部重认
            if not self.func.find_change_point_shop_book(self._hwnd):
                return False  # 连"夺魄"列表都找不到，说明NPC对话框已经关了
            # 面板重新展开需要时间，极速档的 0.04s 不够，至少给 0.25s
            time.sleep(max(self.speed_setting["step_delay"], 0.25))
            _probe: dict = self.func.probe_round(self._hwnd)
            _ready: bool = (_probe.get("recycle_box") is not None
                            or _probe.get("exchange_ok") is not None
                            or _probe.get("result_preview") is not None)
            if _probe.get("capture_ok") and _ready:
                return True
        return False

    def _note_misclick(self):
        """
        记录一次"窗口被连点误关"。

        同一个任务里误关两次，说明当前档位对这台机器/这个界面来说确实太快了：
        把点击后等待放宽一档（只放宽一次，不会越跑越慢），避免一直关了又开。
        """
        self._misclick_count += 1
        if self._misclick_count < 2 or self._slowed:
            return
        self._slowed = True
        self.func.click_after_delay = min(round(self.func.click_after_delay * 1.6, 3), 0.5)
        self.sin_out.emit(f"窗口:{self._hwnd} 已经误关 {self._misclick_count} 次，"
                          f"本次任务内把点击间隔放宽到 {self.func.click_after_delay}s 再继续")

    def _wait_exchange_window(self, quick_timeout: float = 60.0) -> bool:
        """
        兑换窗口不在了先别收工，一直等到窗口回来。

        极速/快速档连点有可能误点到窗口的关闭按钮，这种"关窗"并不是书页兑完了：
        手动点一下 NPC 把兑换窗口打开，就能接着兑。原来只等 60 秒，等不到就结束任务，
        所以体感是"老是自己停"。

        现在分两段：
          · 前 quick_timeout 秒高频探测（每秒一次），窗口一回来立刻接上；
          · 之后转低频（每 10 秒探测、每分钟提示），**不再自己结束任务**。
        只有窗口回来或用户点"停止执行"才退出。
        :param quick_timeout: 高频探测阶段的时长(秒)
        :return: True-窗口回来了(坐标已清空，等下一轮重认); False-用户停止了任务
        """
        _start: float = time.time()
        _quick_deadline: float = _start + quick_timeout
        _next_notice: float = _start + 10.0
        _popup_clicks: int = 0     # 等待期间点掉弹窗的次数(限流，不刷屏)
        _capture_fail: int = 0     # 连续截图失败的次数
        _next_reopen: float = _start  # 下次尝试"点列表重开面板"的时间
        _next_confirm_click: float = _start  # 等待期间补点"确定"的节流
        self.sin_out.emit(f"窗口:{self._hwnd} 兑换窗口不在了，先等一会儿："
                          f"如果是连点误关的，点一下 NPC 打开兑换窗口就会自动接着兑")
        while self.working:
            _quick: bool = time.time() < _quick_deadline
            time.sleep(1.0 if _quick else 10.0)
            if not self.working:
                return False
            _probe: dict = self.func.probe_round(self._hwnd)

            if _probe.get("popup") is not None:
                # "继续修炼"弹窗会盖住整个兑换界面，这时候看不见兑换窗口不等于窗口没了。
                # 原来这里不看弹窗，弹窗一出现就一直"等不到窗口"，白等到超时收工。
                _popup_clicks += 1
                self.func.click_popup(self._hwnd, _probe["popup"])
                if _popup_clicks == 1:
                    self.sin_out.emit(f"窗口:{self._hwnd} 发现“继续修炼”弹窗挡着兑换界面，已点击继续")
                elif _popup_clicks % 20 == 0:
                    self.sin_out.emit(f"窗口:{self._hwnd} “继续修炼”弹窗反复出现 {_popup_clicks} 次，"
                                      f"若一直卡住请人工看一下")
                continue

            if not _probe.get("capture_ok"):
                # 截图失败：窗口被最小化/被完全遮挡，跟"窗口关了"是两回事
                _capture_fail += 1
                if _capture_fail in (1, 10) or _capture_fail % 60 == 0:
                    self.sin_out.emit(f"窗口:{self._hwnd} 截图失败 {_capture_fail} 次，"
                                      f"请确认游戏窗口没有被最小化或被完全遮挡")
                continue
            _capture_fail = 0

            if (self.func.pending_confirm_visible(_probe)
                    and time.time() >= _next_confirm_click):
                # 物品已经在回收栏里、就差点"确定"：补点一次让它继续走完，
                # 不要再傻等"窗口回来"——窗口其实一直都在。
                _next_confirm_click = time.time() + 1.0
                self.func.click_popup(self._hwnd, _probe["exchange_ok"])
                self.sin_out.emit(f"窗口:{self._hwnd} 等待期间发现回收确认框，补点一次“确定”")
                continue

            if (_probe.get("recycle_box") is not None
                    or _probe.get("exchange_ok") is not None
                    or _probe.get("result_preview") is not None):
                # 回收栏空槽 / 单"确定" / 可获得物品任意一个回来，才是兑换面板真正就绪。
                # 只看到书页或夺魄列表不算：那只是对话框还在，面板可能还是关的，
                # 应该继续走下面的"点夺魄列表重开"，不能直接返回。
                self.func.reset_coords()
                self._reopen_count = 0
                self.sin_out.emit(f"窗口:{self._hwnd} 兑换界面还在，继续兑换")
                if _probe.get("recycle_box") is not None:
                    self._note_misclick()
                return True

            if _probe.get("book_page") is not None and time.time() >= _next_reopen:
                # 对话框还在、只是兑换面板关了：点一下"夺魄"列表把它重新调出来。
                # 书页都匹配不到时不要点，否则点到游戏世界里会让角色跑起来
                _next_reopen = time.time() + 5.0
                self.func.find_change_point_shop_book(self._hwnd)
                continue

            if time.time() >= _next_notice:
                _next_notice = time.time() + (10.0 if _quick else 60.0)
                _elapsed: int = int(time.time() - _start)
                if _quick:
                    self.sin_out.emit(f"窗口:{self._hwnd} 还在等兑换窗口（已等 {_elapsed} 秒）")
                else:
                    self.sin_out.emit(f"窗口:{self._hwnd} 仍在等兑换窗口（已等 {_elapsed} 秒）："
                                      f"点一下 NPC 打开兑换窗口就会自动继续；"
                                      f"如果挑战点/书页已经用完，请点“停止执行”结束任务")
        return False

    def run(self):
        self.mutex.lock()  # 先加锁

        # 模板图片缺失时,功能不可用,直接结束
        if not self.func.available:
            self.sin_out.emit(f"幸运币兑换功能不可用：缺少模板图片 {self.func.missing_pics}")
            self.sin_out.emit("请将图片放入 Resources/ImageTemplate/PicLuckyMoney/ 后重启程序")
            self.sin_run_status.emit(False)
            self.mutex.unlock()
            return None

        if not hasattr(self, "speed_setting"):
            self.speed_setting = get_lucky_money_setting()
        _preset: str = self.speed_setting.get("preset", "自定义")
        _skip_result: bool = bool(self.speed_setting.get("skip_result_step", True))  # 是否跳过"可获得的幸运硬币"步骤
        _fast_mode: bool = bool(self.speed_setting.get("fast_mode", True))  # 是否启用坐标复用快速通道

        exchange_count: int = 0  # 已经兑换了多少次
        _popup_clicks: int = 0   # 连续点"继续修炼"弹窗的次数（用于限流，不刷屏）
        _fast_fail: int = 0      # 快速通道连续"点完但界面不对"的轮数
        _retry_round: int = 0    # 识别通道连续"没找到确认按钮"重来的轮数
        self.sin_run_status.emit(True)  # 发送消息，任务开始执行了

        self.sin_out.emit(f"窗口:{self._hwnd} 兑换速度:【{_preset}】"
                          f"(每步{self.speed_setting['step_delay']}s,点击后{self.speed_setting['click_after_delay']}s)\n"
                          f"通道:{'快速(复用坐标,只点不找)' if _fast_mode else '常规(逐步识别)'}  |  "
                          f"结果预览步骤:{'跳过' if _skip_result else '保留'}  |  "
                          f"鼠标:{'瞬移' if self.func.instant_move else '轨迹'}\n"
                          "可在菜单栏 配置-兑换速度 中调整")
        time.sleep(0.5)

        # 鼠标动作本身也有成本：幽灵驱动默认是"轨迹移动每步 4~8ms + 按下释放 30~100ms"，
        # 一次点击光驱动内部就要 100ms 以上。兑换是固定坐标连点，不需要拟人轨迹，
        # 把移动速度拉满、按下释放压到 10~20ms，单次点击能省 100ms 上下（一轮 6 次点击）。
        try:
            _mouse = SetGhostMouse()
            _mouse.set_mouse_movement_speed(10)
            _mouse.set_mouse_move_delay(1, 2)
            _mouse.set_mouse_click_delay(10, 20)
        except Exception:
            pass

        while 1:

            if not self.working:
                break

            self.status_bar.emit(exchange_count)

            # 每轮开始一次性探测：只截一次图，同时判"继续修炼"弹窗和两个锚点位置。
            # 原来是两次调用（弹窗一次、锚点校验一次），每轮多截一屏、多转一次灰度（约 46ms）。
            _probe: dict = self.func.probe_round(self._hwnd)
            if not _probe["capture_ok"]:
                self.sin_out.emit(f"窗口:{self._hwnd} 窗口截图失败,请确认游戏窗口没有被最小化或被完全遮挡")
                self.working = False
                break

            if _probe["popup"] is not None:
                # 弹窗挡着界面，先点掉它，这一轮重来（坐标是刚才那帧顺手拿到的，不用再查）
                _popup_clicks += 1
                self.func.click_popup(self._hwnd, _probe["popup"])
                if _popup_clicks == 1:
                    self.sin_out.emit(f"窗口:{self._hwnd} 发现“继续修炼”弹窗，已点击继续")
                elif _popup_clicks in (20, 60):
                    self.sin_out.emit(f"窗口:{self._hwnd} “继续修炼”弹窗连续出现 {_popup_clicks} 次，"
                                      f"若一直卡住请人工看一下")
                if _popup_clicks >= 20:
                    # 连续点不掉就不要空转，放慢一点再试，避免刷日志刷屏
                    time.sleep(0.5)
                continue
            _popup_clicks = 0

            # ================= 回收确认框还开着：先把上一轮点完 =================
            # 典型卡死现场：物品已经放进回收栏，"确定"按钮和"可获得的幸运硬币"都在，
            # 但"空回收栏"模板匹配不到。旧逻辑会当成关窗，进入长时间待命。
            if self.func.pending_confirm_visible(_probe):
                _state = self._confirm_fast_round()
                if _state == "ok":
                    exchange_count += 1
                    self.sin_out.emit(f"窗口:{self._hwnd} 幸运币兑换成功（第 {exchange_count} 次）")
                    _fast_fail = 0
                    self._reopen_count = 0
                    time.sleep(self.speed_setting["result_delay"])
                    continue
                if _state == "closed":
                    if self._reopen_exchange_window():
                        self.sin_out.emit(f"窗口:{self._hwnd} 兑换窗口已重新打开，继续兑换")
                        continue
                    self._wait_exchange_window()
                    continue
                # retry：界面还在但这一轮没点成，清缓存重新识别
                self.func.reset_coords()
                continue

            # ================= 快速通道：界面没变,直接按缓存坐标连点 =================
            if _fast_mode and _probe["anchors_ok"]:
                if self._run_fast_round(_skip_result):
                    # 最后一步"二次确认"必须看到弹窗才算数：极速档下前面的点击可能落空，
                    # 盲点的话点空了也一样没反馈，会把没兑成的轮次报成成功。
                    _state = self._confirm_fast_round()
                    if _state == "ok":
                        exchange_count += 1
                        self.sin_out.emit(f"窗口:{self._hwnd} 幸运币兑换成功（第 {exchange_count} 次）")
                        _fast_fail = 0
                        self._reopen_count = 0
                        time.sleep(self.speed_setting["result_delay"])
                        continue
                    if _state == "closed":
                        if self._reopen_exchange_window():
                            self.sin_out.emit(
                                f"窗口:{self._hwnd} 兑换窗口被点掉了（极速档位点击过快），已重新打开，继续兑换")
                            _fast_fail = 0
                            self._note_misclick()
                            continue
                        # 自动重开失败：不再结束任务，一直待命到窗口回来（或用户点“停止执行”）
                        self._wait_exchange_window()
                        break
                    # retry：确认框没出现但窗口还在 -> 这一轮点击落空，清缓存改走识别通道
                    _fast_fail += 1
                    self.func.reset_coords()
                    # 只在第 2 轮和每 10 轮提示一次，避免每轮刷屏
                    if _fast_fail == 2 or (_fast_fail > 2 and _fast_fail % 10 == 0):
                        self.sin_out.emit(
                            f"窗口:{self._hwnd} 快速通道连续 {_fast_fail} 轮点完都没弹出确认框，"
                            f"已切回常规识别通道（建议把兑换速度调低一档）")
                    continue
                if not self.working:
                    break
                # 点击没走完,说明界面可能变了,清空坐标改走完整识别
                self.func.reset_coords()
                self.sin_out.emit(f"窗口:{self._hwnd} 快速通道异常,本轮改为重新识别界面元素")
                continue

            # ================= 识别通道：逐步查找并点击,同时把坐标记下来 =================
            # 第一步"元素在不在"已经由上面那一帧的 probe_round 给出，不再重复截图识别

            # 先判兑换窗口：整个 NPC 对话框被关掉时，书页和回收栏会一起消失，
            # 这时候要按"窗口没了"处理（等待/重开），而不是提示"请先打开夺魄书页"直接收工
            if _probe["recycle_box"] is None:
                # 兑换窗口没了先试着自己救回来（点一下"夺魄"列表就能重新调出来），
                # 救不回来再等一会儿：极速档连点容易误关窗口，手动点一下 NPC 就回来了
                if self._reopen_exchange_window():
                    self.sin_out.emit(f"窗口:{self._hwnd} 兑换窗口已重新打开，继续兑换")
                    continue
                # 救不回来就一直待命：等窗口回来接着兑，或用户点“停止执行”
                self._wait_exchange_window()
                continue

            if _probe["book_page"] is None:
                # 兑换窗口在、但技能书页没打开：点一下"夺魄"列表，下一轮再看
                if not self.func.find_change_point_shop_book(self._hwnd):
                    self.sin_out.emit(f"窗口:{self._hwnd} 未发现'夺魄的书页'，请先打开'夺魄'的技能书页页面")
                    self.working = False
                continue

            # 第二步 获取技能书页(复用第一步查到的坐标,省一次全窗口查找)
            if not self._find_with_retry(self.func.click_book_page_cached):
                self.sin_out.emit(f"窗口:{self._hwnd} 未找到技能书页")
                self.working = False
                break

            if not self.working:
                break

            self.sin_out.emit(f"窗口:{self._hwnd} 已获取技能书页")
            self._step_sleep()

            # 第三步 获取技能书页的兑换按钮
            if not self._find_with_retry(self.func.find_change_point_exchange_button):
                self.sin_out.emit(f"窗口:{self._hwnd} 未找到技能书页的兑换按钮")
                self.working = False
                break

            if not self.working:
                break

            self._step_sleep()

            # 第四步 获取背包中的夺魄书页
            if not self._find_with_retry(self.func.find_backpack_item_pic):
                self.sin_out.emit(f"窗口:{self._hwnd} 背包里没有夺魄的书页了，本次共兑换 {exchange_count} 次。"
                                  f"补上书页后重新点“开始执行”即可继续")
                self.working = False
                break

            if not self.working:
                break

            self._step_sleep()

            # 第五步 找到兑换窗口(复用第一步查到的坐标)
            if not self._find_with_retry(self.func.click_recycle_box_cached):
                self.sin_out.emit(f"窗口:{self._hwnd} 未找到兑换窗口")
                self.working = False
                break

            if not self.working:
                break
            self._step_sleep()

            # 第六步 找到兑换结果(可跳过：这步只是为了预览"可获得的幸运硬币",跳过可少一次识别和点击)
            if not _skip_result:
                if not self._find_with_retry(self.func.find_recycle_box_result):
                    self.sin_out.emit(f"窗口:{self._hwnd} 未找到兑换结果")
                    self.working = False
                    break

                if not self.working:
                    break

            # 第七步 确认兑换
            if not self._find_with_retry(self.func.find_exchange_ok):
                # 没找到先别收工：多半是上一步"背包书页"点空了导致物品没进回收栏，
                # 重新识别一轮通常就好了。连续 3 轮都不行才判定是挑战点/书页不足
                _retry_round += 1
                if _retry_round <= 3:
                    self.func.reset_coords()
                    self.sin_out.emit(f"窗口:{self._hwnd} 没找到确认兑换按钮，重新识别一轮"
                                      f"（第 {_retry_round}/3 次）")
                    continue
                self.sin_out.emit(f"窗口:{self._hwnd} 连续 {_retry_round} 轮都找不到确认兑换按钮，"
                                  f"通常是挑战点/书页不足或兑换面板没有完全展开。"
                                  f"本次共兑换 {exchange_count} 次")
                self.working = False
                break
            _retry_round = 0

            if not self.working:
                break
            self._step_sleep()

            # 第八步 二次确认兑换
            if not self._find_with_retry(self.func.find_exchange_re_ok):
                _retry_round += 1
                if _retry_round <= 3:
                    self.func.reset_coords()
                    self.sin_out.emit(f"窗口:{self._hwnd} 点了“确定兑换”但没弹出确认框，重新识别一轮"
                                      f"（第 {_retry_round}/3 次）")
                    continue
                self.sin_out.emit(f"窗口:{self._hwnd} 连续 {_retry_round} 轮都弹不出确认框，"
                                  f"通常是挑战点/书页不足或已达兑换上限。本次共兑换 {exchange_count} 次")
                self.working = False
                break
            _retry_round = 0
            exchange_count += 1
            self.sin_out.emit(f"窗口:{self._hwnd} 幸运币兑换成功（第 {exchange_count} 次）")
            self._reopen_count = 0
            time.sleep(self.speed_setting["result_delay"])

        # 把鼠标移动速度还原成程序启动时的设置，别影响其他任务的手感
        try:
            SetGhostMouse().set_mouse_movement_speed(8)
        except Exception:
            pass

        if exchange_count:
            self.sin_out.emit(f"窗口:{self._hwnd} 兑换任务结束，本次共兑换 {exchange_count} 次")
        self.sin_run_status.emit(False)  # 发送消息，任务结束了
        self.mutex.unlock()  # 解锁
        return None
