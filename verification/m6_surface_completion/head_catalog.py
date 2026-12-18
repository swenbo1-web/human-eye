"""Index geometry names only. No scripts, UI state or lower-body render."""
import hashlib, json, os
from pathlib import Path
import sys
import bpy
SRC = Path(sys.argv[-1]).resolve(strict=True)
with bpy.data.libraries.load(str(SRC), link=False, assets_only=False) as (src,dest):
    names = dict(objects=list(src.objects),collections=list(src.collections))
with (SRC.parent/'NAMES.json').open('x',encoding='utf8') as stream:
    json.dump(dict(source=hashlib.sha256(SRC.read_bytes()).hexdigest(),heads=names,
                   pid=os.getpid()),stream,sort_keys=True,ensure_ascii=True)
