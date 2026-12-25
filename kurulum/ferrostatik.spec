# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

KOK = Path(SPECPATH).resolve().parent
a = Analysis([str(KOK / "ferrostatik" / "__main__.py")], pathex=[str(KOK)],
             datas=[(str(KOK / "bridge" / "bin"), "bridge/bin"), (str(KOK / "kurulum" / "ferrostatik.ico"), "kurulum"),
                   (str(KOK / "sample_data" / "ornek_hangar.fstatik"), "sample_data"), (str(KOK / "LICENSE"), "."), (str(KOK / "docs" / "THIRD_PARTY_LICENSES.md"), "docs")],
             excludes=["tkinter", "matplotlib", "PIL", "pandas", "IPython", "pytest", "ezdxf", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtNetwork",
                       "PySide6.QtWebEngineCore", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtSql", "PySide6.QtPdf"])
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="FerroStatik", upx=False, console=False, icon=str(KOK / "kurulum" / "ferrostatik.ico"))
COLLECT(exe, a.binaries, a.datas, upx=False, name="FerroStatik")
