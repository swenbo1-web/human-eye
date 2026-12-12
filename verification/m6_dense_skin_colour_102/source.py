"""Read Artec Face's indexed texture corners. Check both image-row conventions on native seams."""
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ASSET = Path("D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001")
HISTORY = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input")
CENTRE = 73260


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def load():
    origin = json.loads((ASSET/"SOURCES.json").read_bytes())["artec"]
    zipped = ASSET/"artec_face_original.zip"
    assert digest(zipped) == origin["original_sha256"]
    with ZipFile(zipped) as archive:
        ply = archive.read("face_ply (1)/face.ply")
        jpg = archive.read("face_ply (1)/face.jpg")
        assert archive.read("face_ply (1)/license.txt") == (ASSET/"artec_source_license.txt").read_bytes()
    assert digest(ASSET/"artec_face.ply") == sha256(ply).hexdigest() == origin["asset_sha256"]
    assert sha256(jpg).hexdigest() == "aa8840ab6e09ca2b57803acee462f1a938715ca78fde68a8db8b9357f3d4576f"
    assert Image.open(io.BytesIO(jpg)).size == (4096,4096)
    head, raw = ply.split(b"end_header\n",1)
    assert b"format binary_little_endian" in head and b"property uint tn" in head
    xyz = np.frombuffer(raw,"<f4",150002*3).reshape(-1,3)
    f = np.frombuffer(raw,"u1,(3,)<i4",300000,xyz.nbytes)
    uv = np.frombuffer(raw,"u1,(2,)<f4",153144,xyz.nbytes+f.nbytes)
    rows = np.frombuffer(raw,"u1,<u4,u1,(3,)<i4",300000,xyz.nbytes+f.nbytes+uv.nbytes)
    assert sum(r.nbytes for r in (xyz,f,uv,rows)) == len(raw)
    assert (f["f0"]==3).all() and (rows["f2"]==3).all() and not (uv["f0"].any() or rows["f0"].any())
    assert np.array_equal(np.sort(rows["f1"]),np.arange(len(f)))
    tex_id = np.empty((len(f),3),dtype=np.int32)
    tex_id[rows["f1"]] = rows["f3"]
    faces = f["f1"]
    assert tex_id.min() >= 0 and tex_id.max()<len(uv) and faces.min()>=0 and faces.max()<len(xyz)
    owner = np.full(len(uv),-1)
    owner[tex_id] = faces
    assert np.array_equal(owner[tex_id],faces)
    history = json.loads((HISTORY/"INPUT.json").read_bytes())
    assert digest(HISTORY/"HISTORICAL.blend") == history["history_blend"]["sha256"]
    moment = HISTORY/"HISTORY_WORLD.npz"
    assert digest(moment) == history["expression_repair"]["references"][0]["sha256"]
    with np.load(moment,allow_pickle=False) as archive:
        assert np.array_equal(archive["faces"],faces)
        world = archive["world_mm"]/1000
    basis = np.column_stack((xyz,np.ones(len(xyz))))
    affine = np.linalg.lstsq(basis,world,rcond=None)[0]
    fit_error = float(np.linalg.norm(basis @ affine - world,axis=1).max()*1000)
    assert fit_error < .001
    brief = dict(credit=origin["creator"],page=origin["page"],zip_sha256=digest(zipped),
                 ply_sha256=origin["asset_sha256"],embedded_texture=sha256(jpg).hexdigest(),
                 pose_sha256=digest(HISTORY/"HISTORICAL.blend"),geometry_world_sha256=digest(moment),
                 vertices=len(xyz),faces=len(faces),uv_indices=len(uv),verified_corners=int(faces.size),
                 texture_rows_reordered=int(np.sum(rows["f1"]!=np.arange(len(rows)))),
                 max_fit_error_scene_mm=fit_error,native_face=CENTRE,
                 face_uv_row=int(np.flatnonzero(rows["f1"]==CENTRE)[0]),
                 original_vertices=faces[CENTRE].tolist(),sample_uv_indices=tex_id[CENTRE].tolist())
    return brief,jpg,world,faces,uv["f1"],tex_id,owner,history["expression_repair"]["observation"]["cameras"]


def seam_check(jpg,uv,owner):
    image = np.asarray(Image.open(io.BytesIO(jpg)).convert("RGB"))
    order = np.argsort(owner,kind="stable")
    a,b = order[:-1],order[1:]
    keep = (owner[a]==owner[b]) & (owner[a]>=0) & (np.linalg.norm(uv[a]-uv[b],axis=1)>.01)
    a,b = a[keep],b[keep]
    results = {}
    for reverse in (False,True):
        x,y = np.floor(uv.astype(float)*4096).astype(int).T
        if reverse:
            y = 4095-y
        rgb = image[y,x].astype(float)
        contrast = np.abs(rgb[a]-rgb[b]).mean(axis=1)
        results["bottom_origin" if reverse else "top_origin"] = dict(
            separated_pairs=len(a),mean_seam_mae=float(contrast.mean()),median_seam_mae=float(np.median(contrast)),
            p90_seam_mae=float(np.quantile(contrast,.9)),zero_colour_samples=int(np.sum(rgb.max(axis=1)==0)),
            near_black_samples=int(np.sum(rgb.max(axis=1)<5)))
    return results


if __name__=="__main__":
    summary,jpg,world,faces,uv,indices,owner,cameras=load()
    print(summary,seam_check(jpg,uv,owner))
