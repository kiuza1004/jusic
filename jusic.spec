# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for JusicPro standalone Windows executable."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

project_root = Path(SPECPATH)

def _no_tests(name: str) -> bool:
    parts = name.split(".")
    return "tests" not in parts and "testing" not in parts and "_testing" not in parts

numpy_hidden = collect_submodules("numpy", filter=_no_tests)
pandas_hidden = collect_submodules("pandas", filter=_no_tests)
extra_binaries = collect_dynamic_libs("numpy") + collect_dynamic_libs("pandas")

a = Analysis(
    [str(project_root / "app.py")],
    pathex=[str(project_root)],
    binaries=extra_binaries,
    datas=[
        (str(project_root / "templates"), "templates"),
        (str(project_root / "static"), "static"),
        (str(project_root / "VERSION"), "."),
    ],
    hiddenimports=[
        "core",
        "core.stock_fetcher",
        "core.indicators",
        "core.analyzer",
        "core.backtester",
        "core.storage",
        "bs4",
        "xml.etree.ElementTree",
    ] + numpy_hidden + pandas_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "plotly",
        "scipy",
        "yfinance",
        "curl_cffi",
        "IPython",
        "pytest",
    ],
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
    name="JusicPro",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
