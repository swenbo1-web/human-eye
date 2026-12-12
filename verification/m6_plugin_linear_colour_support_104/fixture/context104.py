import sys
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'m6_plugin_colour_file_delivery_103/fixture'))
from origin103 import app,cold,pin,save,exact,read,rgb,decode,ARCHIVE,ROOT as PREV,OLDER
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
FIX=ROOT/'fixture'
PUBLIC=ROOT/'source/PUBLIC.json'
