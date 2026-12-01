import runpy
import traceback
import sys
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    runpy.run_module('copybook', run_name='__main__')
except Exception:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), '拓字成帖启动失败', 16)
