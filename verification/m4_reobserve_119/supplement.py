"""Separate four-interval capacity control. Do not replace the first one."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from make_controls import SOURCES, geometry, capture, prepare, pin

if __name__=="__main__":
    if "--" in sys.argv:
        folder, key = sys.argv[sys.argv.index("--")+1:]
        capture(Path(folder),key,generator=Path(__file__).resolve(),build_mesh=geometry)
    else:
        folder,binary,install = (Path(k).resolve() for k in sys.argv[1:])
        # Retain the intended oblique positions and four alternative-view
        # obstacles. Move only the original 4 along their original optical rays.
        traps = [(a,g,.035 if a==0 else h,r) for a,g,h,r in SOURCES["several"]]
        prepare(folder,binary,install,cases={"four":dict(curved=False,traps=traps,seed=3188721)},
                generator=Path(__file__).resolve(), supporting=[pin(HERE/"make_controls.py"),
                pin(HERE.parent/"m4_assisted_inspection_115"/"make_cases.py")])
