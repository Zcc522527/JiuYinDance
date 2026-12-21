"""任务素材就绪检查（主界面置灰与设置对话框提示共用）。"""

import os

DRINK_WINE_FILES = ("二锅头.png", "富春水.png", "葡萄酒.png")
LINGXIAO_CORE_FILES = ("dialog_anchor.png", "btn_challenge.png", "btn_compete.png", "btn_quit.png")
LINGXIAO_COMBAT_FILES = ("in_fight.png", "hp_full.png", "hp_low.png", "boss_dead.png", "win.png", "settle_done.png")


def _resource_roots() -> list:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    roots = [
        os.path.join(os.getcwd(), "_internal", "Resources"),
        os.path.join(os.getcwd(), "Resources"),
        os.path.join(here, "Resources"),
    ]
    seen = []
    for root in roots:
        if root not in seen:
            seen.append(root)
    return seen


def find_resource(*parts) -> str:
    """按运行目录与源码目录依次查找资源，找不到返回空串。"""
    for root in _resource_roots():
        path = os.path.join(root, *parts)
        if os.path.exists(path):
            return path
    return ""


def missing_drink_wine_templates() -> list:
    return [name for name in DRINK_WINE_FILES
            if not find_resource("ImageTemplate", "PicDrinkWine", name)]


def _lingxiao_dir() -> str:
    return find_resource("ImageTemplate", "PicLingXiao")


def missing_lingxiao_templates() -> list:
    folder = _lingxiao_dir()
    if not folder or not os.path.isdir(folder):
        return ["全部 23 张模板（PicLingXiao 目录不存在）"]
    names = set(os.listdir(folder))
    missing = [name for name in LINGXIAO_CORE_FILES + LINGXIAO_COMBAT_FILES if name not in names]
    if not any(name.startswith("sect_") and name.endswith(".png") for name in names):
        missing.append("门派徽记(sect_*.png)")
    return missing
