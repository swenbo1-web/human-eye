"""Run the frozen capture engine, directed solely at the 108 private assembly directory."""
from pathlib import Path
import sys,runpy
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source108 import PREV
runpy.run_path(str(PREV/'render106.py'),run_name='__main__')
