"""属性检查：Rust 视觉门控与 ROI 夹取契约（verify/ledger.tsv 的 rust-gate-contract 行）。

从项目根运行：全部成立打印通过数并退出 0，任何一条不成立打印 `FAIL <项>` 并退出 1。
只依赖项目内 Utils.ImageUtils.FindImageTemplate（numpy/cv2 由项目 venv 提供）。
被其它模块 import 时不执行检查（main 入口才跑），避免影响全模块导入冒烟。
"""
import os
import sys

ROOT = os.getcwd()
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from Utils.ImageUtils.FindImageTemplate import (
    _roi_bounds,
    _rust_effective_pixels,
    _rust_worth,
    _template_search_area,
    _RUST_MAX_EFF_PIXELS,
    _RUST_MIN_WORK,
)

def main() -> int:
    passed = 0
    failed = 0

    def check(name, cond):
        nonlocal passed, failed
        if cond:
            passed += 1
        else:
            failed += 1
            print(f"FAIL {name}")


    # 1) 有效向量算力 = ceil(w/64)*64*h
    for w, h, want in [(1, 1, 64), (63, 5, 320), (64, 5, 320), (65, 7, 896), (48, 48, 3072),
                       (26, 144, 9216), (60, 50, 3200), (126, 28, 3584), (0, 10, 640), (-3, 4, 256)]:
        got = _rust_effective_pixels(w, h)
        check(f"eff({w},{h})={got} want {want}", got == want)

    # 2) 校准常量与门槛
    check("max_eff_is_3584", _RUST_MAX_EFF_PIXELS == 3584)
    check("min_work_is_2e7", _RUST_MIN_WORK == 20_000_000)
    FULL = 1904 * 1001

    # 3) 超有效算力上限的模板一律交 cv2
    for w, h in [(26, 144), (32, 113), (48, 84), (80, 80), (92, 117), (260, 134), (400, 300)]:
        check(f"over_cap({w}x{h})", _rust_worth(FULL, w, h) is False)

    # 4) 64 宽模板 eff>2048 交 cv2；eff<=2048 且工作量够仍可走 Rust
    for h in (36, 40, 48, 60, 80):
        check(f"tw64_over_2048(h={h})", _rust_worth(FULL, 64, h) is False)
    for h in (20, 28):
        check(f"tw64_small_still_rust(h={h})", _rust_worth(FULL, 64, h) is True)

    # 5) 工作量不足 2e7 交 cv2
    check("low_work_rejected", _rust_worth(90 * 90, 32, 32) is False)
    check("low_work_boundary", _rust_worth(312_500, 1, 1) is True)
    check("low_work_below_boundary", _rust_worth(312_499, 1, 1) is False)

    # 6) 已标定的整帧快路径模板仍走 Rust
    for w, h in [(48, 48), (83, 26), (60, 50), (126, 28)]:
        check(f"fast_full_frame({w}x{h})", _rust_worth(FULL, w, h) is True)

    # 7) ROI 夹取始终落在画面内且非空
    cases = [
        ((10, 20, 300, 400), 1000, 800, (10, 20, 300, 400)),
        ((-50, -50, 200, 200), 100, 100, (0, 0, 100, 100)),
        ((500, 500, 100, 100), 100, 100, (99, 99, 100, 100)),
        ((10, 10, 5, 5), 100, 100, (10, 10, 11, 11)),
        ((0, 0, 99999, 99999), 640, 480, (0, 0, 640, 480)),
    ]
    for roi, sw, sh, want in cases:
        got = _roi_bounds(roi, sw, sh)
        check(f"roi_bounds({roi},{sw}x{sh})={got} want {want}", got == want)
        if got is not None:
            x1, y1, x2, y2 = got
            check(f"roi_inside({roi})", 0 <= x1 < x2 <= sw and 0 <= y1 < y2 <= sh)
    for bad in (None, "abc", (1, 2, 3), [1, 2, 3]):
        check(f"roi_invalid({bad!r})", _roi_bounds(bad, 100, 100) is None)

    # 8) 模板搜索面积：ROI 装不下模板回退整图
    check("area_full_when_no_roi", _template_search_area(None, 50, 50, 100, 100) == 10000)
    check("area_roi", _template_search_area((0, 0, 40, 40), 50, 50, 100, 100) == 10000)
    check("area_roi_fit", _template_search_area((0, 0, 60, 60), 50, 50, 100, 100) == 3600)
    check("area_roi_exact", _template_search_area((0, 0, 50, 50), 50, 50, 100, 100) == 2500)

    print(f"结果: {passed} 项通过, {failed} 项失败")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
