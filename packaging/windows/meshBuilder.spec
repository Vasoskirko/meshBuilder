# PyInstaller executes this spec on Windows; resources retain source-relative paths.
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

TOOLS = Path(SPECPATH)
SOURCE = Path(os.environ['MESHBUILDER_SOURCE_ROOT']).resolve()
sys.path.insert(0, str(SOURCE))
os.environ['QT_API'] = 'pyside6'
os.environ['MPLBACKEND'] = 'QtAgg'
a = Analysis(
    [str(TOOLS / 'launcher.py')],
    pathex=[str(SOURCE), str(TOOLS)],
    binaries=[],
    datas=[(str(SOURCE / 'docs' / 'tdc_measurements.md'), 'docs'),
           (str(SOURCE / 'tmc' / 'TMC_Hybrid.java'), 'tmc'),
           (str(SOURCE / 'tmc' / 'analyse_series.py'), 'tmc'),
           (str(SOURCE / 'tmc' / 'README.md'), 'tmc')],
    hiddenimports=collect_submodules('meshbuilder') + collect_submodules('iapws'),
    hookspath=[], hooksconfig={'matplotlib': {'backends': ['QtAgg']}},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'tkinter', 'IPython', 'pytest'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [('X utf8', None, 'OPTION')], exclude_binaries=True, name='meshBuilder',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='meshBuilder')
