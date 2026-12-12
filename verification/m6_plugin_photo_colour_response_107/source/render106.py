"""Run the verified 106 Blender capture engine with 107-only output and current source."""
from pathlib import Path
import sys,runpy
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source107 import PREV
runpy.run_path(str(PREV/'render106.py'),run_name='__main__')
