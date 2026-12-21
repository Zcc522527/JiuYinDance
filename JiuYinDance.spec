# -*- mode: python ; coding: utf-8 -*-
"""JiuYinDance 打包配置

体积控制要点（2026-11-25）：
1. 不再对 PySide6 做 collect_all —— 原来会把 WebEngine(194MB)、Qt Designer、QML(25MB)、
   全量翻译(59MB)、opengl32sw(20MB) 全部塞进包里，而本程序只用 QtCore/QtGui/QtWidgets。
2. 裁掉 OpenCV 的 videoio ffmpeg 解码器（29MB）——程序只处理截图，不读视频。
3. 只保留简体中文翻译，Qt 标准按钮仍是中文。
"""
import os

from PyInstaller.utils.hooks import collect_all

datas = [('Resources', 'Resources')]
binaries = []
hiddenimports = ['win32timezone']

# Rust 视觉核心（模板匹配 DLL，RustVision.py 按同目录相对路径加载；缺失时自动回退 OpenCV）
rust_vision_dll = os.path.join(SPECPATH, 'Utils', 'ImageUtils', 'jiuyin_vision.dll')
if os.path.exists(rust_vision_dll):
    binaries.append((rust_vision_dll, 'Utils/ImageUtils'))

# OCR（ppocronnx 自带 onnx 模型）与推理运行库
for _pkg in ('ppocronnx', 'onnxruntime', 'cv2'):
    _d, _b, _h = collect_all(_pkg)
    datas += _d
    binaries += _b
    hiddenimports += _h

# 只带简体中文翻译（qtbase 是标准按钮/对话框的翻译）
try:
    import PySide6

    _tr_dir = os.path.join(os.path.dirname(PySide6.__file__), 'translations')
    for _qm in ('qtbase_zh_CN.qm', 'qt_zh_CN.qm'):
        _src = os.path.join(_tr_dir, _qm)
        if os.path.exists(_src):
            datas.append((_src, 'PySide6/translations'))
except Exception:
    pass

# 未使用的大块依赖，显式排除（避免 hook 顺带拉进来）
excludes = [
    'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick',
    'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuick3D',
    'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets', 'PySide6.QtCharts',
    'PySide6.QtDataVisualization', 'PySide6.Qt3DCore', 'PySide6.Qt3DRender',
    'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation', 'PySide6.Qt3DExtras',
    'PySide6.QtDesigner', 'PySide6.QtUiTools', 'PySide6.QtTest', 'PySide6.QtSql',
    'PySide6.QtBluetooth', 'PySide6.QtPositioning', 'PySide6.QtSerialPort',
    'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtSensors',
    'PySide6.QtWebSockets', 'PySide6.QtWebChannel', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
    'matplotlib', 'scipy', 'pandas', 'sympy', 'mpmath', 'IPython', 'jupyter',
    'notebook', 'pytest', 'docutils', 'sklearn',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# 截图处理用不到视频解码器，去掉 29MB
_DROP_BINARIES = ('opencv_videoio_ffmpeg',)
a.binaries = [item for item in a.binaries
              if not any(key in item[0].lower() for key in _DROP_BINARIES)]
# Qt 的软件 OpenGL 兜底库用不到（本程序不做 3D 渲染）
_DROP_FILES = ('opengl32sw.dll',)
a.binaries = [item for item in a.binaries
              if not any(item[0].lower().endswith(key) for key in _DROP_FILES)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='JiuYinDance',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='JiuYinDance',
)
