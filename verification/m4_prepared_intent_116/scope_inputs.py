"""Build independent analytic targets for an integration check, separate from the study."""
from pathlib import Path
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_pairs import prepare, capture, designate, pin, check, put, open_pin


def shape(case):
    from make_sources import generate
    points, faces = generate(dict(carrier="bow",meshing=110682,origin_m=[0.,0.],angle=0.,height_m=0.))
    def adjust(x, y, z):
        # A smooth bump of compact support on the registered target only.
        a, b = case["centre_mm"]
        d = ((x*1000-a)/9.)**2 + ((y*1000-b)/8.)**2
        return x,y,z+.00095*case["sign"]*max(0.,1.-d)**3
    return [adjust(*v) for v in points], faces


def generate(root, binary, installation):
    root.mkdir()
    cases={k:dict(centre_mm=p,sign=s) for k,p,s in (
        ("current",[0,0],0), ("same",[0,0],0), ("near",[-8,8],1),
        ("far",[-8,8],-1), ("other",[8,-8],1))}
    prepare(root/"inputs",binary,installation,cases=cases,generator=Path(__file__).resolve(),
            supporting=[pin(HERE/"make_pairs.py")])
    data=open_pin(pin(root/"inputs/CASES.json"))
    refs={}
    for k in cases:
        if k=="current":
            continue
        (root/k).mkdir()
        refs[k]=designate(root/k,data,"current",k)
    print(put(root/"DESIGNATIONS.json",refs))


if __name__=="__main__":
    if "--" in sys.argv:
        folder, digest = sys.argv[sys.argv.index("--")+1:]
        capture(Path(folder), digest, generator=Path(__file__).resolve(),build_mesh=shape)
    else:
        generate(*(Path(x).resolve() for x in sys.argv[1:]))
