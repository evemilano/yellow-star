# -*- mode: python ; coding: utf-8 -*-
"""Spec PyInstaller di Yellow Star: onedir, windowed.

Da lanciare dalla root del repo:

    venv/Scripts/python.exe -m PyInstaller packaging/yellowstar.spec --noconfirm

Output in build/ (temporanei) e dist/YellowStar/YellowStar.exe (entrambi in
.gitignore). Le risorse in sola lettura finiscono accanto all'eseguibile
(sys._MEIPASS, lette con src.paths.resource_path); i dati scrivibili vanno in
%LOCALAPPDATA%\\YellowStar (src.paths.user_path, override YELLOWSTAR_HOME).
Verifica: YellowStar.exe --selftest, --selftest-pool e --selftest-train (con windowed l'esito
e' in <user_path>/logs/selftest*.json).
"""

import os

from PyInstaller.utils.hooks import collect_submodules

# SPECPATH e' la cartella di questo file (packaging/)
ROOT = os.path.dirname(SPECPATH)


def _res(*parts):
    return os.path.join(ROOT, *parts)


# (sorgente, cartella di destinazione relativa a _MEIPASS)
datas = [
    (_res("assets"), "assets"),
    (_res("dashboard", "index.html"), "dashboard"),
    (_res("ai", "neat_config.txt"), "ai"),
    (_res("LICENSE"), "."),
    (_res("THIRD_PARTY_LICENSES.txt"), "."),
]
# Genoma allenato: incluso solo se c'e' (dopo il cambio di osservazione v3
# manca finche' il training non ne produce uno nuovo)
for _name in ("best_genome.pkl", "best_genome_meta.json", "start_genome.pkl"):
    if os.path.isfile(_res("ai", _name)):
        datas.append((_res("ai", _name), "ai"))

# I moduli di src sono importati in modo lazy dentro main(): li elenchiamo
# comunque tutti per non dipendere dall'analisi del bytecode
hiddenimports = collect_submodules("src") + ["settings"]

# Dipendenze di sviluppo presenti nel venv ma non usate dal gioco (numpy invece
# serve a TRAIN FAST)
excludes = ["scipy", "soundfile", "pytest", "_pytest", "tkinter",
            "PyInstaller"]

a = Analysis(
    [_res("main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="YellowStar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=_res("assets", "gfx", "icon.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="YellowStar",
)
