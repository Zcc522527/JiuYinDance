# -*- coding: utf-8 -*-
"""设置对话框的公共构件

几个速度设置对话框（兑换/开包/狭路相逢/凌霄城/自动技能）都要用同样的
"小数输入框 + 一键把一组数值写进界面"，原来每个文件各抄一份，
改一处要同步五处。统一放这里，各对话框只保留一行委托。
"""
from PySide6 import QtWidgets


def make_spin_box(min_value: float, max_value: float, step: float,
                  suffix: str = " 秒") -> QtWidgets.QDoubleSpinBox:
    """带单位后缀、两位小数的秒数输入框"""
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(min_value, max_value)
    spin.setSingleStep(step)
    spin.setDecimals(2)
    spin.setSuffix(suffix)
    return spin


def make_int_spin(min_value: int, max_value: int, step: int,
                  suffix: str = "") -> QtWidgets.QSpinBox:
    """整数输入框"""
    spin = QtWidgets.QSpinBox()
    spin.setRange(min_value, max_value)
    spin.setSingleStep(step)
    spin.setSuffix(suffix)
    return spin


def apply_spin_values(spins: tuple, values: tuple):
    """
    把一组数值写进一组输入框，写的过程中屏蔽信号。

    必须屏蔽：setValue 会触发 valueChanged，而那个槽负责"手动改参数就把档位
    切成自定义"，不屏蔽的话选中档位后立刻会被自己改成"自定义"。

    用 try/finally 兜住：万一某个 setValue 抛异常，也不会把信号永久屏蔽住
    （那样用户后续改数值界面就没反应了）。
    """
    for spin in spins:
        spin.blockSignals(True)
    try:
        for spin, value in zip(spins, values):
            spin.setValue(float(value))
    finally:
        for spin in spins:
            spin.blockSignals(False)
