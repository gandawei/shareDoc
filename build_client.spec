# -*- mode: python ; coding: utf-8 -*-
import os

# 从 .env 读取控制台开关
_console = True
try:
    from dotenv import load_dotenv
    load_dotenv("client/.env")
    _val = os.getenv("CONSOLE_ENABLED", "true").strip().lower()
    _console = _val in ("1", "true", "yes", "on")
except Exception:
    pass

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        "pdf2image",
        "PIL",
        "watchdog",
        "requests",
        "dotenv",
        "cv2",
        "numpy",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="扫描件同步客户端",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=_console,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
