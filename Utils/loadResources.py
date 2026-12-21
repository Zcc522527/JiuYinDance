# encodings: utf-8
import json
import os.path

import yaml

from Utils.dataClass import DancePicGrey, DancePicGreen, DmDll, GhostDll, DancePicWhz, BackpackItem, GoodsOptStatus, \
    MapPic, TruckCarReceiveTask, TruckCarPic, FindTruckCarTaskNPC, Team, PersonStatusAndBuff, MapPointNum, MyFight, \
    MarketPic, ChallengePoint2LuckyMoney, LingXiaoCityPic, DrinkWinePic
from Utils.projectPath import PathUtil


def _get_dir_path() -> str:
    """
    获取项目目录
    :return:
    """
    # return PathUtil().get_path_from_resources("../Resources/config.yaml")
    return PathUtil().get_path_from_resources("FilePath.yaml")


def _get_project_path() -> str:
    """
    项目目录
    :return:
    """
    return PathUtil().get_root_path()


def _get_dir_map_goods_point_path() -> str:
    """
    地图采集物坐标list
    """
    return PathUtil().get_path_from_resources("mapGoodsPointList.json")


def update_map_goods_point_list(content_list: list):
    """
    更新地图采集物坐标配置文件
    :param content_list
    :return:
    """

    if len(content_list) == 0:
        return None
    if not os.path.exists(_get_dir_map_goods_point_path()):
        file = open(_get_dir_map_goods_point_path(), "w")
        file.close()
    with open(_get_dir_map_goods_point_path(), 'w', encoding="gbk") as file:
        json.dump(content_list, file, ensure_ascii=False, indent=4)
        return None


def get_map_goods_point_list() -> list:
    """
    获取地图资源坐标
    """
    with open(_get_dir_map_goods_point_path(), 'r', encoding="gbk") as f:
        fs = f.read()
        res = json.loads(fs)
        return res


def get_map_goods_point_list_by_selected() -> list:
    """
    查询已经选中的地图路线
    """
    _res: list = get_map_goods_point_list()
    map_point_list = []
    _first_line_point_list: list = []
    for pp in _res:
        is_selected: bool = pp.get("selected")
        _first_line_point_list = pp.get("map_point")
        if is_selected is False:
            continue
        map_point_list: list = pp.get("map_point")
    if len(map_point_list) == 0:
        # 如果没有设置采集路线，那么默认那第一个
        map_point_list = _first_line_point_list
    return map_point_list


def _get_dir_skill_group() -> str:
    """
    获取技能组
    """
    return PathUtil().get_path_from_resources("SkillSetting.json")

def get_skill_group_list() -> dict:
    """
    获取技能组
    """
    with open(_get_dir_skill_group(), 'r', encoding="gbk") as f:
        fs = f.read()
        res = json.loads(fs)
        return res


def update_skill_group_list(*args, **kwargs):
    """
    更新配置文件
    :param kwargs: dance_threshold, whz_dance_threshold, is_debug
    :return:
    """
    with open(_get_dir_skill_group(), 'w', encoding="gbk") as file:
        dict_skill = kwargs.get("_skill_dict")
        json.dump(dict_skill, file, ensure_ascii=False, indent=4)


class GetConfig:
    def __init__(self):
        # 用 with 读完就关：原来把文件对象挂在 self.fs 上靠 __del__ 关，
        # 一旦 yaml 解析抛异常（配置写坏了），__init__ 中途退出、self.fs 根本没
        # 赋上值，__del__ 里的 self.fs.close() 又会抛 AttributeError，
        # 变成一条没法定位的 "Exception ignored in __del__"。
        with open(_get_dir_path(), encoding="UTF-8") as fs:
            self.__datas = yaml.load(fs, Loader=yaml.FullLoader)
        self.project_dir: str = _get_project_path()

    def get_dll_dm(self) -> DmDll:
        """
        大漠驱动的dll
        :return:
        """
        dll_dm = DmDll()
        dll_dm.dll_dm = self.project_dir + self.__datas["keyBoardMouseDll"]["dmDll"]["dm"]
        dll_dm.dll_dm_reg = self.project_dir + self.__datas["keyBoardMouseDll"]["dmDll"]["dm_reg"]
        return dll_dm

    def get_dll_ghost(self) -> GhostDll:
        """
        幽灵键鼠的dll
        :return:
        """
        ghost_dm = GhostDll()
        ghost_dm.dll_ghost = self.project_dir + self.__datas["keyBoardMouseDll"]["ghostDll"]["ghost_dll"]
        return ghost_dm

    def get_dance_grey_pic(self) -> DancePicGrey:
        """
        团练授业按钮图标
        :return:
        """
        pic_dance: DancePicGrey = DancePicGrey()
        pic_dance.dance_J = self.project_dir + self.__datas["DanceGrey"]["j"]
        pic_dance.dance_K = self.project_dir + self.__datas["DanceGrey"]["k"]
        pic_dance.dance_Up = self.project_dir + self.__datas["DanceGrey"]["up"]
        pic_dance.dance_Down = self.project_dir + self.__datas["DanceGrey"]["down"]
        pic_dance.dance_Left = self.project_dir + self.__datas["DanceGrey"]["left"]
        pic_dance.dance_Right = self.project_dir + self.__datas["DanceGrey"]["right"]
        return pic_dance

    def get_dance_green_pic(self) -> DancePicGreen:
        """
        绿色的上下左右，用于漠西风涛
        :return:
        """
        dance_green: DancePicGreen = DancePicGreen()
        # 赋值
        dance_green.dance_Left = self.project_dir + self.__datas["DanceGreen"]["left"]
        dance_green.dance_Right = self.project_dir + self.__datas["DanceGreen"]["right"]
        dance_green.dance_Up = self.project_dir + self.__datas["DanceGreen"]["up"]
        dance_green.dance_Down = self.project_dir + self.__datas["DanceGreen"]["down"]
        return dance_green

    def get_dance_whz_pic(self) -> DancePicWhz:
        """
        绿色的上下左右，用于挖宝、隐士、势力任务
        :return:
        """
        dance_whz: DancePicWhz = DancePicWhz()
        # 赋值
        dance_whz.dance_whz_Left = self.project_dir + self.__datas["WhzDance"]["left"]
        dance_whz.dance_whz_Right = self.project_dir + self.__datas["WhzDance"]["right"]
        dance_whz.dance_whz_Up = self.project_dir + self.__datas["WhzDance"]["up"]
        dance_whz.dance_whz_Down = self.project_dir + self.__datas["WhzDance"]["down"]
        return dance_whz

    def get_backpack_item_pic(self) -> BackpackItem:
        """
        获取背包中的物品
        :return:
        """
        _back_item: BackpackItem = BackpackItem()
        _back_item.goods_bag_tag_clickable = self.project_dir + self.__datas["ItemBackpack"]["backPack_unclick_status"]
        _back_item.goods_bag_tag_clicked = self.project_dir + self.__datas["ItemBackpack"]["backPack_clicked_status"]
        _back_item.gift_card = self.project_dir + self.__datas["ItemBackpack"]["gift_card"]
        _back_item.run_goods = self.project_dir + self.__datas["ItemBackpack"]["yu_feng_shen_shui"]
        _back_item.material_bag_tag_clickable = self.project_dir + self.__datas["ItemBackpack"]["backPack_cailiao_unclick_status"]
        _back_item.material_bag_tag_clicked = self.project_dir + self.__datas["ItemBackpack"]["backPack_cailiao_clicked_status"]
        _back_item.seed = self.project_dir + self.__datas["ItemBackpack"]["seed"]  # 种子
        _back_item.fertilizer = self.project_dir + self.__datas["ItemBackpack"]["fei_liao"]  # 肥料
        _back_item.hidden_realm_item_package = self.project_dir + self.__datas["ItemBackpack"]["hidden_realm_item_package"]  # 禁地物品包
        _back_item.material_item_package = self.project_dir + self.__datas["ItemBackpack"]["material_item_package"]  # 材料包
        return _back_item

    def get_drink_wine_pic(self) -> DrinkWinePic:
        """
        自动喝酒用的酒名模板。
        用 .get 兜底：DrinkWine 段没配或者缺某一种酒，只让那一种空着（识别时跳过并提示缺素材），
        不能让整份配置读不出来。
        """
        _pic: DrinkWinePic = DrinkWinePic()
        _section: dict = self.__datas.get("DrinkWine") or {}
        if not isinstance(_section, dict):
            _section = {}
        for _field, _yaml_key in (("er_guo_tou", "er_guo_tou"),
                                  ("fu_chun_shui", "fu_chun_shui"),
                                  ("pu_tao_jiu", "pu_tao_jiu")):
            _rel = _section.get(_yaml_key)
            setattr(_pic, _field, self.project_dir + _rel if isinstance(_rel, str) and _rel.strip() else "")
        return _pic

    def get_goods_opt_status(self) -> GoodsOptStatus:
        """
        获取物品操作的状态
        :return:
        """
        _goods_opt_status: GoodsOptStatus = GoodsOptStatus()
        _goods_opt_status.open_loading = self.project_dir + self.__datas["OptStatus"]["item_open_loading"]  # 打开中、使用中
        _goods_opt_status.get_all_goods = self.project_dir + self.__datas["OptStatus"]["get_all_goods"]  # 获取所有
        return _goods_opt_status

    def get_map_pic(self) -> MapPic:
        """
        地图
        :return:
        """
        _map: MapPic = MapPic()
        _map.pos_x = self.project_dir + self.__datas["Map"]["point_x"]
        _map.pos_y = self.project_dir + self.__datas["Map"]["point_y"]
        _map.plus_map = self.project_dir + self.__datas["Map"]["map_plus_max"]
        _map.search_pos = self.project_dir + self.__datas["Map"]["search_pos"]
        _map.result_point = self.project_dir + self.__datas["Map"]["search_pos_result"]
        return _map

    def get_team(self):
        """
        队伍
        """
        team = Team()
        team.create_team = self.project_dir + self.__datas["team"]["create_team"]
        team.leave_team = self.project_dir + self.__datas["team"]["leave_team"]
        team.flag_team = self.project_dir + self.__datas["team"]["flag_team"]
        team.flag_team_status = self.project_dir + self.__datas["team"]["flag_team_status"]
        return team

    def get_track_car(self):
        """
        获取镖车的目的地
        """
        get_track_car = TruckCarReceiveTask()
        # 寻找NPC并对话
        get_track_car.receive_task_talk = self.project_dir + self.__datas["PicTruckCar"]["receive_task_talk"]
        # 选择目的地和镖车类型
        get_track_car.receive_task = self.project_dir + self.__datas["PicTruckCar"]["receive_task"]
        get_track_car.receive_task_confirm = self.project_dir + self.__datas["PicTruckCar"]["receive_task_confirm"]
        # 成都
        get_track_car.task_chengdu_GaiBang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["GaiBang"]
        get_track_car.task_chengdu_NanGongShiJia = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["NanGong"]
        get_track_car.task_chengdu_QianDengZheng = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["QianDengZheng"]
        get_track_car.task_chengdu_ShenJiaBao = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["ShenJiaBao"]
        # 燕京
        get_track_car.task_yanjing_DongFangShiJia = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["DongFang"]
        get_track_car.task_yanjing_JiMingYi = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["JiMingYi"]
        get_track_car.task_yanjing_JunMaChang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["JunMaChang"]
        get_track_car.task_yanjing_YiRenZhuang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["YiRenZhuang"]
        # 苏州
        get_track_car.task_suzhou_YongCuiShanZhuang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["YongCuiShanZhuang"]
        get_track_car.task_suzhou_WuWangMu = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["WuWangMu"]
        get_track_car.task_suzhou_CaiShiChang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["CaiShiChang"]
        get_track_car.task_suzhou_BaoChuanChang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["BaoChuanChang"]
        # 金陵
        get_track_car.task_jinlin_MeiHuaMen = self.project_dir + self.__datas["PicTruckCar"]["Area"]["JinLing"]["MeiHuaMen"]
        get_track_car.task_jinlin_HuangJiaLieChang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["JinLing"]["HuangJiaLieChang"]
        get_track_car.task_jinlin_MoChouHu = self.project_dir + self.__datas["PicTruckCar"]["Area"]["JinLing"]["MoChouHu"]
        # 洛阳
        get_track_car.task_luoyang_BaoDuZhai = self.project_dir + self.__datas["PicTruckCar"]["Area"]["LuoYang"]["BaoDuZhai"]
        get_track_car.task_luoyang_YanMenShiJia = self.project_dir + self.__datas["PicTruckCar"]["Area"]["LuoYang"]["YanMenShiJia"]
        get_track_car.task_luoyang_QinWangFu = self.project_dir + self.__datas["PicTruckCar"]["Area"]["LuoYang"]["QinWangFu"]
        # 车型
        get_track_car.car_type_little = self.project_dir + self.__datas["PicTruckCar"]["car_type_little"]
        get_track_car.car_type_medium = self.project_dir + self.__datas["PicTruckCar"]["car_type_medium"]
        get_track_car.car_type_big = self.project_dir + self.__datas["PicTruckCar"]["car_type_big"]
        # npc对话
        get_track_car.break_npc_talk = self.project_dir + self.__datas["PicTruckCar"]["break_npc_talk"]
        return get_track_car

    def truck_task(self) -> TruckCarPic:
        truck = TruckCarPic()
        truck.car_flag = self.project_dir + self.__datas["TruckCarPic"]["car_flag"]
        truck.task_flag_status = self.project_dir + self.__datas["TruckCarPic"]["task_flag_status"]
        truck.task_flags_yellow_car = self.project_dir + self.__datas["TruckCarPic"]["task_flags_yellow_car"]
        truck.task_star_mode = self.project_dir + self.__datas["TruckCarPic"]["task_star_mode"]
        truck.task_monster_fight = self.project_dir + self.__datas["TruckCarPic"]["task_monster_fight"]
        truck.task_monster_target = self.project_dir + self.__datas["TruckCarPic"]["task_monster_target"]
        truck.task_monster_target_skil = self.project_dir + self.__datas["TruckCarPic"]["task_monster_target_skill"]
        truck.task_car_selected = self.project_dir + self.__datas["TruckCarPic"]["task_car_selected"]
        truck.fight_other_truck_car = self.project_dir + self.__datas["TruckCarPic"]["fight_other_truck_car"]
        # 每日任务
        truck.day_task_step_1 = self.project_dir + self.__datas["PicTruckCar"]["day_task_step1"]
        truck.day_task_step_2 = self.project_dir + self.__datas["PicTruckCar"]["day_task_step2"]
        truck.day_task_step_3 = self.project_dir + self.__datas["PicTruckCar"]["day_task_step3"]

        return truck

    def find_track_car_task(self):
        """
        寻找地图上的接镖NPC
        """
        truck_car_task = FindTruckCarTaskNPC()
        truck_car_task.qin_xiu = self.project_dir + self.__datas["PicTruckCar"]["qin_xiu"]
        truck_car_task.qin_xiu_activity_list = self.project_dir + self.__datas["PicTruckCar"]["qin_xiu_activity_list"]
        truck_car_task.qin_xiu_truck_car_task = self.project_dir + self.__datas["PicTruckCar"]["qin_xiu_truck_car_task"]
        truck_car_task.bang_hui = self.project_dir + self.__datas["PicTruckCar"]["bang_hui"]

        # 成都
        truck_car_task.task_point_chengdu = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["address"]
        truck_car_task.task_point_chengdu_npc = self.project_dir + self.__datas["PicTruckCar"]["Area"]["chengdu"]["npc"]
        # 燕京
        truck_car_task.task_point_yanjing = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["address"]
        truck_car_task.task_point_yanjing_npc = self.project_dir + self.__datas["PicTruckCar"]["Area"]["YanJin"]["npc"]
        # 金陵
        truck_car_task.task_point_jinling = self.project_dir + self.__datas["PicTruckCar"]["Area"]["JinLing"]["address"]
        truck_car_task.task_point_jinling_npc = self.project_dir + self.__datas["PicTruckCar"]["Area"]["JinLing"]["npc"]
        # 苏州
        truck_car_task.task_point_suzhou = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["address"]
        truck_car_task.task_point_suzhou_npc = self.project_dir + self.__datas["PicTruckCar"]["Area"]["SuZhou"]["npc"]
        # 洛阳
        truck_car_task.task_point_luoyang = self.project_dir + self.__datas["PicTruckCar"]["Area"]["LuoYang"]["address"]
        truck_car_task.task_point_luoyang_npc = self.project_dir + self.__datas["PicTruckCar"]["Area"]["LuoYang"]["npc"]
        return truck_car_task

    def find_person_buff(self) -> PersonStatusAndBuff:
        """
        右上角人物buff
        :return:
        """
        _buff = PersonStatusAndBuff()
        _buff.run_goods_ready = self.project_dir + self.__datas["PersonBuff"]["yu_feng_shen_shui_ready"]
        _buff.run_goods_buff = self.project_dir + self.__datas["PersonBuff"]["yu_feng_shen_shui_run"]
        _buff.sit_blood = self.project_dir + self.__datas["PersonBuff"]["person_blood_full"]
        _buff.null_blood = self.project_dir + self.__datas["PersonBuff"]["person_blood_less"]
        return _buff

    def find_person_point(self) -> MapPointNum:
        """
        人物右上角的坐标值
        :return:
        """
        _point: MapPointNum = MapPointNum()
        _point.zero = self.project_dir + self.__datas["PersonPoint"]["zero"]
        _point.one = self.project_dir + self.__datas["PersonPoint"]["one"]
        _point.two = self.project_dir + self.__datas["PersonPoint"]["two"]
        _point.three = self.project_dir + self.__datas["PersonPoint"]["three"]
        _point.four = self.project_dir + self.__datas["PersonPoint"]["four"]
        _point.five = self.project_dir + self.__datas["PersonPoint"]["five"]
        _point.six = self.project_dir + self.__datas["PersonPoint"]["six"]
        _point.seven = self.project_dir + self.__datas["PersonPoint"]["seven"]
        _point.eight = self.project_dir + self.__datas["PersonPoint"]["eight"]
        _point.nine = self.project_dir + self.__datas["PersonPoint"]["nine"]
        _point.d = self.project_dir + self.__datas["PersonPoint"]["d"]
        _point.f = self.project_dir + self.__datas["PersonPoint"]["f"]
        return _point

    def find_my_fight(self) -> MyFight:
        """
        我的战斗
        :return:
        """
        _my_fight: MyFight = MyFight()
        _my_fight.my_fight = self.project_dir + self.__datas["MyFight"]["my_fight"]
        _my_fight.xuan_ji_mi_jing = self.project_dir + self.__datas["MyFight"]["xuan_ji_mi_jing"]
        _my_fight.registration_competition = self.project_dir + self.__datas["MyFight"]["registration"]  # 个人报名
        return _my_fight

    def get_market_pic(self) -> MarketPic:
        """
        世界竞拍
        """
        __market_pic = MarketPic()
        # 外框和竞拍
        __market_pic.main_line = self.project_dir + self.__datas["MarketPic"]["main_line"]
        __market_pic.follow_line = self.project_dir + self.__datas["MarketPic"]["follow_line"]
        __market_pic.ok = self.project_dir + self.__datas["MarketPic"]["ok"]
        __market_pic.plus_price_10 = self.project_dir + self.__datas["MarketPic"]["plus_price"]
        __market_pic.plus_price_50 = self.project_dir + self.__datas["MarketPic"]["plus_price_50"]
        __market_pic.plus_price_100 = self.project_dir + self.__datas["MarketPic"]["plus_price_100"]
        __market_pic.summit_price = self.project_dir + self.__datas["MarketPic"]["summit_price"]
        __market_pic.bidding_man = self.project_dir + self.__datas["MarketPic"]["bidding_man"]
        __market_pic.bidder_man = self.project_dir + self.__datas["MarketPic"]["bidder_man"]

        # 售价
        __market_pic.price_zero = self.project_dir + self.__datas["MarketPic"]["sell_price"]["zero"]
        __market_pic.price_one = self.project_dir + self.__datas["MarketPic"]["sell_price"]["one"]
        __market_pic.price_two = self.project_dir + self.__datas["MarketPic"]["sell_price"]["two"]
        __market_pic.price_three = self.project_dir + self.__datas["MarketPic"]["sell_price"]["three"]
        __market_pic.price_four = self.project_dir + self.__datas["MarketPic"]["sell_price"]["four"]
        __market_pic.price_five = self.project_dir + self.__datas["MarketPic"]["sell_price"]["five"]
        __market_pic.price_six = self.project_dir + self.__datas["MarketPic"]["sell_price"]["six"]
        __market_pic.price_seven = self.project_dir + self.__datas["MarketPic"]["sell_price"]["seven"]
        __market_pic.price_eight = self.project_dir + self.__datas["MarketPic"]["sell_price"]["eight"]
        __market_pic.price_nine = self.project_dir + self.__datas["MarketPic"]["sell_price"]["nine"]
        __market_pic.price_tag = self.project_dir + self.__datas["MarketPic"]["sell_price"]["money_tag"]
        __market_pic.price_ding = self.project_dir + self.__datas["MarketPic"]["sell_price"]["ding"]
        __market_pic.price_liang = self.project_dir + self.__datas["MarketPic"]["sell_price"]["liang"]
        __market_pic.price_wen = self.project_dir + self.__datas["MarketPic"]["sell_price"]["wen"]
        # 物品列表
        # 残卷(内功、武学、拓本)
        __market_pic.bing_xin_jue = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["bing_xin"]  # 冰心诀
        __market_pic.gu_pu_can_juan_jue_shi_gao_shou = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["gu_pu_jue_shi_gao_shou"]  # 古朴残卷-绝世高手
        __market_pic.tai_ji_quan = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["tai_ji_quan"]  # 太极拳
        __market_pic.han_xiao_jue = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["han_xiao_jue"]  # 寒宵诀
        __market_pic.xin_zhai_mi_lu = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["xin_zhai_mi_lu"]  # 心斋秘箓
        __market_pic.da_gou_ba_jue = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["da_gou_gun_fa"]  # 打勾八绝
        __market_pic.nian_hua_gong = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["long_zhua_shou"]  # 拈花功
        __market_pic.ta_ben = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["ta_ben_sui_pian"]  # 拓本碎片
        __market_pic.wu_wang_shen_gong  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["wu_wang_shen_gong"]  # 无妄神功
        __market_pic.xing_he_jian_lv  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["xing_he_jian_lv"]  # 星河剑律参悟图
        __market_pic.xing_he_jian_lv_can_po  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["can_po_xing_tu"]  # 星河剑律残破星图
        __market_pic.du_ha_jing  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["ha_ma_gong"]  # 毒哈经
        __market_pic.hun_yuan_gong  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["hun_yuan_gong"]  # 混元功
        __market_pic.fen_tian_ling  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["fen_tian_ling"]  # 焚天令
        __market_pic.ta_ben_ruo_shui_shen_dian  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["ruo_shui_shen_dian_ta_ben"]  # 若水神点拓本
        __market_pic.ruo_shui_shen_dian  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["ruo_shui_shen_dian"]  # 若水神点
        __market_pic.xue_hai_dao_gang  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["xue_hai_dao_gang"]  # 血海刀罡
        __market_pic.xue_hai_mo_dao_lu  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["xue_hai_mo_dao"]  # 血海魔刀
        __market_pic.zui_xian_lu  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["zui_xian_lu"]  # 醉先箓
        __market_pic.mei_ying_jian_fa  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["mei_ying_jian_fa"]  # 魅影剑法
        __market_pic.can_yang = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["can_yang"]  # 残阳
        __market_pic.wu_xing_xin_fa = self.project_dir + self.__datas["MarketPic"]["goods_list"]["book_fragments"]["wu_xing_xin_fa"]  # 五行心法
        # 以下是道具
        __market_pic.wu_cai_huan  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["props"]["wu_cai_huan"]  # 五彩环
        __market_pic.ba_zhu_ling  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["props"]["ba_zhu_ling"]  # 霸主令
        __market_pic.jin_yin_hua  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["props"]["jin_yin_hua"]  # 金银花
        __market_pic.jue_meng_dan  = self.project_dir + self.__datas["MarketPic"]["goods_list"]["props"]["jiao_meng_dan"]  # 觉梦丹
        __market_pic.jiao_hua_ji = self.project_dir + self.__datas["MarketPic"]["goods_list"]["props"]["jiao_hua_ji"]  # 觉梦丹
        return __market_pic

    def get_change_2_lucky_money(self) -> ChallengePoint2LuckyMoney:
        """
        挑战点换幸运硬币
        """
        __change_pic = ChallengePoint2LuckyMoney()
        __change_pic.challenge_point_shop_book = self.project_dir + self.__datas["LuckyMoney"]["left_menu_skill_book"]
        __change_pic.challenge_point_book_page = self.project_dir + self.__datas["LuckyMoney"]["left_menu_lucky_skill_page"]
        __change_pic.challenge_point_exchange_button = self.project_dir + self.__datas["LuckyMoney"]["button_exchange"]
        __change_pic.backpack_item_pic = self.project_dir + self.__datas["LuckyMoney"]["backpack_skill_page"]
        __change_pic.recycle_box = self.project_dir + self.__datas["LuckyMoney"]["middle_recycle_box"]
        __change_pic.recycle_box_result = self.project_dir + self.__datas["LuckyMoney"]["middle_recycle_box_result"]
        __change_pic.exchange_ok = self.project_dir + self.__datas["LuckyMoney"]["button_exchange_ok"]
        __change_pic.exchange_re_ok = self.project_dir + self.__datas["LuckyMoney"]["button_exchange_re_ok"]
        __change_pic.continue_practice = self.project_dir + self.__datas["LuckyMoney"]["continue_practice"]
        return __change_pic

    def get_lingxiao_city_pic(self) -> LingXiaoCityPic:
        """
        凌霄城单人挑战用到的模板图
        注意: 模板图缺失时,对应字段为空字符串,由业务层统一收集并提示,不在读取配置时抛异常
        """
        __lx_pic = LingXiaoCityPic()
        _section: dict = self.__datas.get("LingXiaoCity") or {}

        def _path_of(key: str) -> str:
            """取 LingXiaoCity 段下的某个路径,缺失返回空字符串"""
            _value = _section.get(key)
            return self.project_dir + _value if isinstance(_value, str) and _value else ""

        __lx_pic.dialog_anchor = _path_of("dialog_anchor")
        __lx_pic.already_done = _path_of("already_done")
        __lx_pic.btn_challenge = _path_of("btn_challenge")
        __lx_pic.btn_compete = _path_of("btn_compete")
        __lx_pic.btn_quit = _path_of("btn_quit")
        __lx_pic.no_points = _path_of("no_points")
        __lx_pic.in_fight = _path_of("in_fight")
        __lx_pic.hp_full = _path_of("hp_full")
        __lx_pic.hp_low = _path_of("hp_low")
        __lx_pic.boss_dead = _path_of("boss_dead")
        __lx_pic.win = _path_of("win")
        __lx_pic.settle_done = _path_of("settle_done")
        __lx_pic.claim = _path_of("claim")

        _sect: dict = _section.get("sect") or {}
        for _key in ("gb", "jzt", "tm", "sl", "em", "kl", "mj", "jlg", "wd", "jyw"):
            _value = _sect.get(_key)
            setattr(__lx_pic, f"sect_{_key}",
                    self.project_dir + _value if isinstance(_value, str) and _value else "")
        return __lx_pic


# ---------------- 幸运币兑换速度配置 ----------------

# 各档位参数: (每步操作延时, 点击前等待, 点击后等待, 兑换成功后等待)
# 档位参数：(每步操作延时, 点击前等待, 点击后等待, 兑换成功后等待)
LUCKY_MONEY_SPEED_PRESET: dict = {
    "稳健": (0.25, 0.10, 0.30, 0.80),
    "标准": (0.15, 0.08, 0.20, 0.50),
    "快速": (0.08, 0.05, 0.12, 0.30),
    "极速": (0.04, 0.04, 0.06, 0.15),
    "狂暴": (0.02, 0.02, 0.03, 0.08),
}

DEFAULT_LUCKY_MONEY_SETTING: dict = {
    # 2026-11-29：鼠标移动/按下释放的驱动延时已经压到最低（见任务线程 run()），
    # 剩下的等待只由档位控制，所以默认给到"极速"；如果实测有漏点，向上调一档即可
    "preset": "极速",
    "step_delay": 0.04,
    "click_before_delay": 0.02,
    "click_after_delay": 0.06,
    "result_delay": 0.15,
    "skip_result_step": True,  # 跳过"可获得的幸运硬币"这一步(少一次识别+点击)
    "fast_mode": True,  # 复用上一轮识别到的元素坐标,只点不找
    # 固定坐标连点时把鼠标直接定位到目标(无轨迹)：一轮 6 次点击能省几百毫秒。
    # 万一某些环境下定位不准导致点偏，把它改成 false 就退回拟人轨迹
    "instant_move": True,
}


def _get_dir_lucky_money_setting() -> str:
    """
    幸运币兑换速度配置文件
    """
    return PathUtil().get_path_from_resources("LuckyMoneySetting.json")


def get_lucky_money_setting() -> dict:
    """
    读取幸运币兑换速度配置,文件缺失或损坏时返回默认配置
    """
    setting = dict(DEFAULT_LUCKY_MONEY_SETTING)
    try:
        with open(_get_dir_lucky_money_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return setting
        for key in ("step_delay", "click_before_delay", "click_after_delay", "result_delay"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                # 限制在合理区间,避免配置成0导致操作过快丢失
                setting[key] = min(max(float(value), 0.01), 5.0)
        if isinstance(data.get("preset"), str):
            setting["preset"] = data["preset"]
        for key in ("skip_result_step", "fast_mode", "instant_move"):
            value = data.get(key)
            if isinstance(value, bool):
                setting[key] = value
    except Exception:
        return setting
    return setting


def update_lucky_money_setting(setting: dict) -> bool:
    """
    保存幸运币兑换速度配置
    """
    try:
        with open(_get_dir_lucky_money_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False


# 自动开包拾取默认配置
DEFAULT_OPEN_BAG_SETTING: dict = {
    "open_bag_key": "F1",
    "preset": "快速",
    "step_delay": 0.08,
    "click_before_delay": 0.05,
    "click_after_delay": 0.12,
    "result_delay": 0.30,
    "fast_mode": True,
}

OPEN_BAG_SPEED_PRESET: dict = {
    "稳健": (0.25, 0.10, 0.30, 0.80),
    "标准": (0.15, 0.08, 0.20, 0.50),
    "快速": (0.08, 0.05, 0.12, 0.30),
    "极速": (0.04, 0.04, 0.06, 0.15),
}


def _get_dir_open_bag_setting() -> str:
    """
    自动开包拾取配置文件
    """
    return PathUtil().get_path_from_resources("OpenBagSetting.json")


def get_open_bag_setting() -> dict:
    """
    读取自动开包拾取配置，文件缺失或损坏时返回默认配置
    """
    setting = dict(DEFAULT_OPEN_BAG_SETTING)
    try:
        with open(_get_dir_open_bag_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return setting
        if isinstance(data.get("open_bag_key"), str):
            setting["open_bag_key"] = data["open_bag_key"].strip() or "F1"
        for key in ("step_delay", "click_before_delay", "click_after_delay", "result_delay"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                setting[key] = min(max(float(value), 0.01), 5.0)
        if isinstance(data.get("preset"), str):
            setting["preset"] = data["preset"]
        if isinstance(data.get("fast_mode"), bool):
            setting["fast_mode"] = data["fast_mode"]
    except Exception:
        return setting
    return setting


def update_open_bag_setting(setting: dict) -> bool:
    """
    保存自动开包拾取配置
    """
    try:
        with open(_get_dir_open_bag_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False


# ---------------- 狭路相逢配置 ----------------

DEFAULT_XIA_LU_XIANG_FENG_SETTING: dict = {
    "preset": "快速",
    "step_delay": 0.30,
    "click_before_delay": 0.05,
    "click_after_delay": 0.12,
}

XIA_LU_XIANG_FENG_SPEED_PRESET: dict = {
    "稳健": (0.80, 0.10, 0.30),
    "标准": (0.50, 0.08, 0.20),
    "快速": (0.30, 0.05, 0.12),
    "极速": (0.15, 0.04, 0.06),
}


def _get_dir_xia_lu_xiang_feng_setting() -> str:
    """
    狭路相逢配置文件
    """
    return PathUtil().get_path_from_resources("XiaLuXiangFengSetting.json")


def get_xia_lu_xiang_feng_setting() -> dict:
    """
    读取狭路相逢配置，文件缺失或损坏时返回默认配置
    """
    setting = dict(DEFAULT_XIA_LU_XIANG_FENG_SETTING)
    try:
        with open(_get_dir_xia_lu_xiang_feng_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return setting
        for key in ("step_delay", "click_before_delay", "click_after_delay"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                setting[key] = min(max(float(value), 0.01), 5.0)
        if isinstance(data.get("preset"), str):
            setting["preset"] = data["preset"]
    except Exception:
        return setting
    return setting


def update_xia_lu_xiang_feng_setting(setting: dict) -> bool:
    """
    保存狭路相逢配置
    """
    try:
        with open(_get_dir_xia_lu_xiang_feng_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False


# ---------------- 自动释放技能配置 ----------------

DEFAULT_AUTO_SKILL_SETTING: dict = {
    "skill_keys": ["1", "2", "3"],   # 技能按键序列,按顺序循环释放
    "skill_interval": 0.60,          # 每个技能之间的间隔(秒)
    "key_hold": 0.05,                # 按键按住时长(秒)
    "round_interval": 1.00,          # 每轮技能放完后的间隔(秒)
    "use_tab": True,                 # 是否切换目标
    "tab_key": "Tab",                # 切换目标的按键
    "tab_every_rounds": 3,           # 每几轮切换一次目标(1=每轮)
    "return_origin": True,           # 是否回到启动时的鼠标坐标
    "return_every_rounds": 1,        # 每几轮回到一次原点(1=每轮)
    "click_origin": False,           # 回到原点后是否左键点击一下(用于选中目标)
    "click_before_target": False,    # 每轮开始时是否先左键点击一下目标
    "max_rounds": 0,                 # 最多执行多少轮(0=不限)
    "start_delay": 5.0,              # 启动后等待多少秒开始,用于摆放鼠标位置
}


def _get_dir_auto_skill_setting() -> str:
    """
    自动释放技能配置文件
    """
    return PathUtil().get_path_from_resources("AutoSkillSetting.json")


def get_auto_skill_setting() -> dict:
    """
    读取自动释放技能配置，文件缺失或损坏时返回默认配置
    """
    setting = dict(DEFAULT_AUTO_SKILL_SETTING)
    setting["skill_keys"] = list(DEFAULT_AUTO_SKILL_SETTING["skill_keys"])
    try:
        with open(_get_dir_auto_skill_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return setting
        # 技能按键序列
        keys = data.get("skill_keys")
        if isinstance(keys, str):
            keys = [k.strip() for k in keys.replace("，", ",").split(",")]
        if isinstance(keys, list):
            valid_keys = [str(k).strip() for k in keys if str(k).strip()]
            if valid_keys:
                setting["skill_keys"] = valid_keys
        # 数值项
        for key in ("skill_interval", "key_hold", "round_interval", "start_delay"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                setting[key] = min(max(float(value), 0.0), 60.0)
        # 整数项
        for key in ("tab_every_rounds", "return_every_rounds", "max_rounds"):
            value = data.get(key)
            if isinstance(value, int):
                setting[key] = min(max(int(value), 0), 99999)
        # 字符串项
        if isinstance(data.get("tab_key"), str):
            setting["tab_key"] = data["tab_key"].strip() or "Tab"
        # 开关项
        for key in ("use_tab", "return_origin", "click_origin", "click_before_target"):
            if isinstance(data.get(key), bool):
                setting[key] = data[key]
    except Exception:
        return setting
    return setting


def update_auto_skill_setting(setting: dict) -> bool:
    """
    保存自动释放技能配置
    """
    try:
        with open(_get_dir_auto_skill_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False


# ---------------- 鼠标连点配置 ----------------

DEFAULT_AUTO_CLICKER_SETTING: dict = {
    # hold  : 按住触发键连点，松开即停
    # toggle: 按一下开始连点，再按一下停止
    # auto  : 不需要任何触发键，任务一启动就一直连点，按「停止执行」/鼠标中键结束。
    #         想要「只连点左键、不按触发键、随便按 WASD 走路」就用这个。
    #         注意：触发键和连点键不能是同一个（注入的点击会冲掉按住状态），
    #         所以 auto 模式压根不读触发键。
    "mode": "hold",
    "trigger_type": "mouse",        # mouse: 鼠标键触发 / keyboard: 键盘键触发
    "trigger_button": "left",       # 触发用的鼠标键: left/right/middle
    "trigger_key": "F8",            # 触发用的键盘键(键盘触发时生效)
    "click_button": "left",         # 连点时点击的鼠标键: left/right/middle
    "frequency": 10.0,              # 连点频率(次/秒)
    "click_hold": 0.05,             # 每次点击的按下保持时长(秒)，太短游戏可能识别不到
    "max_duration": 0.0,            # 单次连点最多持续多少秒(0=不限)
    "total_limit": 0,               # 本次任务最多点击多少次(0=不限)
    "start_delay": 3.0,             # 启动后等待多少秒开始
}

# 鼠标键与驱动按键码的映射(1:左键 2:中键 3:右键)
MOUSE_BUTTON_CODE: dict = {"left": 1, "middle": 2, "right": 3}
# 鼠标键与Windows虚拟键码的映射(用于物理状态检测)
MOUSE_BUTTON_VK: dict = {"left": 0x01, "right": 0x02, "middle": 0x04}


def _get_dir_auto_clicker_setting() -> str:
    """
    鼠标连点配置文件
    """
    return PathUtil().get_path_from_resources("AutoClickerSetting.json")


def get_auto_clicker_setting() -> dict:
    """
    读取鼠标连点配置，文件缺失或损坏时返回默认配置
    """
    setting = dict(DEFAULT_AUTO_CLICKER_SETTING)
    try:
        with open(_get_dir_auto_clicker_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return setting
        if data.get("trigger_type") in ("mouse", "keyboard"):
            setting["trigger_type"] = data["trigger_type"]
        if data.get("mode") in ("hold", "toggle", "auto"):
            setting["mode"] = data["mode"]
        elif "mode" not in data:
            # 旧配置没写 mode：默认全自动，避免「按住 + 触发键=连点键」把自己关掉
            setting["mode"] = "auto"
        for key, valid in (("trigger_button", MOUSE_BUTTON_CODE),
                           ("click_button", MOUSE_BUTTON_CODE)):
            if data.get(key) in valid:
                setting[key] = data[key]
        if isinstance(data.get("trigger_key"), str):
            setting["trigger_key"] = data["trigger_key"].strip() or "F8"
        for key, limit in (("frequency", 30.0), ("max_duration", 600.0),
                           ("start_delay", 60.0), ("click_hold", 1.0)):
            value = data.get(key)
            if isinstance(value, (int, float)):
                setting[key] = min(max(float(value), 0.0), limit)
        if isinstance(data.get("total_limit"), int):
            setting["total_limit"] = min(max(int(data["total_limit"]), 0), 9999999)
        # 频率下限 1 次/秒
        setting["frequency"] = max(setting["frequency"], 1.0)
    except Exception:
        return setting
    return setting


def update_auto_clicker_setting(setting: dict) -> bool:
    """
    保存鼠标连点配置
    """
    try:
        with open(_get_dir_auto_clicker_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False

# ---------------- 凌霄城单人挑战配置 ----------------

# 十大门派的键名与显示名(与 FilePath.yaml 的 sect 段、模板文件名一一对应)
LINGXIAO_SECT_LIST: tuple = (
    ("gb", "丐帮"),
    ("jzt", "君子堂"),
    ("tm", "唐门"),
    ("sl", "少林"),
    ("em", "峨眉"),
    ("kl", "昆仑派"),
    ("mj", "明教"),
    ("jlg", "极乐谷"),
    ("wd", "武当"),
    ("jyw", "锦衣卫"),
)

DEFAULT_LINGXIAO_CITY_SETTING: dict = {
    "preset": "标准",
    "step_delay": 0.40,            # 每个动作后的最小间隔
    "click_before_delay": 0.05,    # 鼠标移动到位后到按下之间的等待
    "click_after_delay": 0.15,     # 点击之后等界面响应
    "poll_interval": 0.50,         # 界面没有变化时的轮询间隔(避免空转吃满 CPU)
    "skill_keys": ["1", "2", "3", "4"],  # 战斗技能键,按顺序循环
    "skill_interval": 0.60,        # 技能之间的间隔(秒)
    "key_hold": 0.05,              # 按键按住时长(秒)
    "tab_key": "Tab",             # 切换目标
    "tab_every_rounds": 3,         # 每几轮切一次目标(1=每轮)
    "retreat_key": "",             # 低血撤退/解控键,空字符串表示不按
    "retreat_hp": "low",           # 识别到哪种血条时按撤退键: low=低血
    "fight_timeout": 150.0,        # 单关最长战斗时间(秒),超时按失败处理并退出
    "max_sect": 10,                # 本次最多挑战几个势力(0=所有未完成的)
    "sect_order": [k for k, _ in LINGXIAO_SECT_LIST],  # 势力挑战顺序
    "settle_wait": 8.0,            # 结算界面出现后等待领奖的时间(秒)
}

LINGXIAO_CITY_SPEED_PRESET: dict = {
    # 名称: (step_delay, click_before_delay, click_after_delay, poll_interval)
    "稳健": (0.80, 0.10, 0.30, 0.80),
    "标准": (0.40, 0.05, 0.15, 0.50),
    "快速": (0.20, 0.04, 0.10, 0.30),
}


def _get_dir_lingxiao_city_setting() -> str:
    """凌霄城挑战配置文件"""
    return PathUtil().get_path_from_resources("LingXiaoCitySetting.json")


def get_lingxiao_city_setting() -> dict:
    """
    读取凌霄城挑战配置,文件缺失或损坏时返回默认配置
    数值项统一做范围校验,避免手改配置写出 0 或负数导致空转/卡死
    """
    setting = dict(DEFAULT_LINGXIAO_CITY_SETTING)
    setting["skill_keys"] = list(DEFAULT_LINGXIAO_CITY_SETTING["skill_keys"])
    setting["sect_order"] = list(DEFAULT_LINGXIAO_CITY_SETTING["sect_order"])
    try:
        with open(_get_dir_lingxiao_city_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return setting
    if not isinstance(data, dict):
        return setting

    if isinstance(data.get("preset"), str):
        setting["preset"] = data["preset"]
    for _key, _low, _high in (("step_delay", 0.05, 5.0),
                              ("click_before_delay", 0.0, 2.0),
                              ("click_after_delay", 0.02, 3.0),
                              ("poll_interval", 0.1, 5.0),
                              ("skill_interval", 0.2, 5.0),
                              ("key_hold", 0.01, 1.0),
                              ("fight_timeout", 20.0, 1800.0),
                              ("settle_wait", 0.0, 120.0)):
        _value = data.get(_key)
        if isinstance(_value, (int, float)):
            setting[_key] = min(max(float(_value), _low), _high)
    for _key in ("max_sect", "tab_every_rounds"):
        _value = data.get(_key)
        if isinstance(_value, int):
            setting[_key] = max(0 if _key == "max_sect" else 1, _value)

    _keys = data.get("skill_keys")
    if isinstance(_keys, list):
        _clean = [str(k) for k in _keys if isinstance(k, (str, int)) and str(k).strip()]
        if _clean:
            setting["skill_keys"] = _clean[:9]
    _order = data.get("sect_order")
    if isinstance(_order, list):
        _valid = {k for k, _ in LINGXIAO_SECT_LIST}
        _clean_order = [k for k in _order if isinstance(k, str) and k in _valid]
        if _clean_order:
            # 补齐没写到的势力,保证不会因为配置漏项而少打
            _clean_order += [k for k in setting["sect_order"] if k not in _clean_order]
            setting["sect_order"] = _clean_order
    for _key in ("tab_key", "retreat_key"):
        _value = data.get(_key)
        if isinstance(_value, str):
            setting[_key] = _value.strip()
    return setting


def update_lingxiao_city_setting(setting: dict) -> bool:
    """保存凌霄城挑战配置"""
    try:
        with open(_get_dir_lingxiao_city_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False


# ---------------- 自动喝酒(练酒量)配置 ----------------

# 三种酒在配置里的名字 -> 模板字段名，顺序就是同时存在多种酒时的优先顺序
DRINK_WINE_LIST: tuple = (
    ("二锅头", "er_guo_tou"),
    ("富春水", "fu_chun_shui"),
    ("葡萄酒", "pu_tao_jiu"),
)

# 酒量档位 -> 每碗之间大致要等的秒数。
# 来源：游戏里酒量小等 buff 到 15 秒、酒量中到 25 秒再喝下一碗就不会醉；
# 大/海量 官方攻略没给准数，先按 35/45 秒保守给默认值，设置界面里可以按实测自己改。
DRINK_WINE_CAPACITY_WAIT: dict = {
    "小": 15.0,
    "中": 25.0,
    "大": 35.0,
    "海量": 45.0,
}

DEFAULT_DRINK_WINE_SETTING: dict = {
    "wines": ["二锅头", "富春水", "葡萄酒"],  # 启用哪几种酒(按此顺序优先匹配)
    "bag_key": "b",                        # 开/关背包的按键
    "pace_mode": "capacity",               # capacity=按酒量档位, fixed=固定间隔
    "capacity": "小",                       # 当前酒量档位(小/中/大/海量)
    "capacity_wait": dict(DRINK_WINE_CAPACITY_WAIT),  # 每个档位每碗等待的秒数
    "fixed_interval": 15.0,                # 固定间隔模式：每碗等待秒数
    "max_bowls": 0,                        # 最多喝几碗, 0=不限
    "open_bag_wait": 0.60,                 # 按开包键后等多久再截图
    "click_before_delay": 0.08,            # 鼠标移到酒后等多久再右键
    "click_after_delay": 0.25,             # 右键喝酒后等多久
}


def _get_dir_drink_wine_setting() -> str:
    """自动喝酒配置文件"""
    return PathUtil().get_path_from_resources("DrinkWineSetting.json")


def get_drink_wine_setting() -> dict:
    """
    读取自动喝酒配置，文件缺失或损坏时返回默认配置。
    数值项统一做范围校验，避免手改配置写出 0 或负数导致空转。
    """
    setting: dict = dict(DEFAULT_DRINK_WINE_SETTING)
    setting["wines"] = list(DEFAULT_DRINK_WINE_SETTING["wines"])
    setting["capacity_wait"] = dict(DRINK_WINE_CAPACITY_WAIT)
    try:
        with open(_get_dir_drink_wine_setting(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return setting
    if not isinstance(data, dict):
        return setting

    _valid_names = [name for name, _ in DRINK_WINE_LIST]
    _wines = data.get("wines")
    if isinstance(_wines, list):
        _clean = [str(w) for w in _wines if isinstance(w, str) and w in _valid_names]
        # 去重并保持配置顺序
        _dedup = []
        for _w in _clean:
            if _w not in _dedup:
                _dedup.append(_w)
        setting["wines"] = _dedup
    if isinstance(data.get("bag_key"), str) and data["bag_key"].strip():
        setting["bag_key"] = data["bag_key"].strip()
    if data.get("pace_mode") in ("capacity", "fixed"):
        setting["pace_mode"] = data["pace_mode"]
    if data.get("capacity") in DRINK_WINE_CAPACITY_WAIT:
        setting["capacity"] = data["capacity"]

    _waits = data.get("capacity_wait")
    if isinstance(_waits, dict):
        for _cap in DRINK_WINE_CAPACITY_WAIT:
            _value = _waits.get(_cap)
            if isinstance(_value, (int, float)):
                setting["capacity_wait"][_cap] = min(max(float(_value), 1.0), 600.0)

    for _key, _low, _high in (("fixed_interval", 1.0, 600.0),
                              ("open_bag_wait", 0.1, 5.0),
                              ("click_before_delay", 0.0, 2.0),
                              ("click_after_delay", 0.02, 3.0)):
        _value = data.get(_key)
        if isinstance(_value, (int, float)):
            setting[_key] = min(max(float(_value), _low), _high)
    _value = data.get("max_bowls")
    if isinstance(_value, int) and not isinstance(_value, bool):
        setting["max_bowls"] = min(max(int(_value), 0), 99999)
    return setting


def update_drink_wine_setting(setting: dict) -> bool:
    """保存自动喝酒配置"""
    try:
        with open(_get_dir_drink_wine_setting(), "w", encoding="utf-8") as f:
            json.dump(setting, f, ensure_ascii=False, indent=4)
        return True
    except Exception:
        return False
