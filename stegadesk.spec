# PyInstaller spec: build with  pyinstaller stegadesk.spec   (run on Windows; produces dist/StegaDesk/)
# NOTE: written but not built in the development sandbox (no Windows / PySide6 there).
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None
a = Analysis(
    ["run_stegadesk.py"],
    pathex=["."],
    datas=[("app/content/learn_content.json", "app/content")],
    hiddenimports=collect_submodules("app") + collect_submodules("stegano") + ["scipy.io.wavfile"],
    excludes=["tkinter", "matplotlib", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtMultimedia"],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StegaDesk", console=False)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, name="StegaDesk")
