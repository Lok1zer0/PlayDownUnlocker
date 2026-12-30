# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['play.py'],
    pathex=[],
    binaries=[('verify/VikingWindow.exe', 'verify'), ('verify/*.dll', 'verify')],
    datas=[('ui','ui'),('verify/*.txt', 'verify'),('verify/ubol.zip','verify')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter','numpy','pandas','matplotlib','scipy','PySide6','PyQt5','PyQt6','IPython','pytest','torch'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PlayDownUnlocker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    icon='ui/play.ico',
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

