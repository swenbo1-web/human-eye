"""106 private preparation environment. Separate output roots, fixed read-only helpers."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
PRIOR=HERE.parents[1]/'m6_plugin_photo_colour_reference_105/source'
sys.path.insert(0,str(PRIOR))
import common105,release105,scenarios105
PREVIOUS=common105.OUT
from release105 import *
HERE=Path(__file__).resolve().parent
ROOT=ROOT.with_name('M6-PLUGIN-COHERENT-PHOTO-COLOUR-106')
VAULT=ROOT/'vault'
OUT=ROOT/'source'
for helper in (common105,release105,scenarios105):
    helper.ROOT=ROOT
    helper.VAULT=VAULT
    helper.OUT=OUT


def geometry(item,edge):
    with np.load(check(item['native']),allow_pickle=False) as n:
        assert n['texel_interpolation'].item()=='Linear'
        uv=n['uv'].astype(float).reshape(-1,3,2)*[edge,-edge]+[0,edge]
        xyz=n['points']@n['world'][:3,:3].T+n['world'][:3,3]
        return uv,xyz[n['faces']]


def locate(p,uv,lo,hi):
    hits=[]
    for f in np.where((lo<=p).all(1)&(p<=hi).all(1))[0]:
        basis=np.c_[uv[f],np.ones(3)]
        if abs(np.linalg.det(basis))<1e-9: continue
        w=np.r_[p,1.]@np.linalg.inv(basis)
        if np.min(w)>1e-7:
            hits.append((int(f),w))
    return hits


def save_png(data,dest):
    from PIL import Image
    with dest.open("xb") as stream:
        Image.fromarray(data).save(stream,format='PNG')
    return pin(dest)
