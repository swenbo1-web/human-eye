"""Pin two independently released scan meshes for prospective testing. No fitting or patch scoring."""
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
from urllib.request import Request, urlopen
from zipfile import ZipFile

import numpy as np


OUT = Path(__file__).resolve().parent
ARCHIVES = Path("D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001")
ARTEC = "https://prod-cdn.artec3d.com/content-hub-3dmodels/face-ply.zip?VersionId=6g9JuIcjqZTAwqQVfv1iMu_ppfUGOOpZ"
LPS = "https://raw.githubusercontent.com/mrdoob/three.js/r169/examples/models/gltf/LeePerrySmith/"


def keep(path, data):
    if path.exists():
        assert path.read_bytes() == data
    else:
        with path.open("xb") as f:
            f.write(data)


def fetch(url, name, expected=None):
    path = ARCHIVES/name
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(Request(url, headers={"User-Agent":"HumanEye geometry research"}), timeout=15) as response:
            data = response.read()
    if expected:
        assert sha256(data).hexdigest() == expected
    keep(path, data)
    return data


def measures(xyz, tri):
    assert tri.ndim == 2 and tri.shape[1] == 3 and xyz.shape[1] == 3
    assert np.isfinite(xyz).all() and tri.min() >= 0 and tri.max() < len(xyz)
    edges = np.sort(tri[:, [[0,1], [1,2], [2,0]]].reshape(-1, 2), axis=1)
    a, b = np.unique(edges,axis=0).T
    length = np.linalg.norm(xyz[a]-xyz[b], axis=1)
    return {"vertex_records":len(xyz), "triangles":len(tri), "native_bbox_spans":np.ptp(xyz,axis=0).tolist(),
            "native_edge_length_p10_p50_p90":np.quantile(length,[.1,.5,.9]).tolist()}


def artec():
    name = "artec_face_original.zip"
    data = fetch(ARTEC, name, "b2c7cd4e55849f85e786c5fdb74fe7f89ff135499429ec9464db21f175f275a7")
    with ZipFile(io.BytesIO(data)) as archive:
        raw = archive.read("face_ply (1)/face.ply")
        terms = archive.read("face_ply (1)/license.txt")
    for name_, data_ in (("artec_face.ply",raw),("artec_source_license.txt",terms)):
        keep(ARCHIVES/name_,data_)
    end = raw.index(b"\n", raw.index(b"end_header")) + 1
    header, body = raw[:end], memoryview(raw)[end:]
    info = header.decode().splitlines()
    assert "format binary_little_endian 1.0" in info
    n = int(next(line.split()[-1] for line in info if line.startswith("element vertex ")))
    m = int(next(line.split()[-1] for line in info if line.startswith("element face ")))
    xyz = np.frombuffer(body, "<f4", count=n*3).reshape(n,3)
    record = np.dtype([("length","u1"),("vertices","<i4",(3,))])
    faces = np.frombuffer(body, record, count=m, offset=n*12)
    assert np.all(faces["length"]==3)
    return {"creator":"Artec Group inc. / Artec 3D", "title":"Face", "page":"https://www.artec3d.com/3d-models/face",
            "format":"native PLY from publisher ZIP", "asset_path":str(ARCHIVES/"artec_face.ply"), "original_url":ARTEC,
            "original_sha256":sha256(data).hexdigest(), "asset_sha256":sha256(raw).hexdigest(),
            "included_terms":"CC BY 3.0", "publisher_page_terms":"CC BY 4.0", "local_attribution":str(ARCHIVES/"artec_source_license.txt"),
            **measures(xyz.astype(float),faces["vertices"])}


def lee():
    filename = "LeePerrySmith.glb"
    raw = fetch(LPS+filename,filename,"402b8a8ac9f03232e6d64b5962929703a069daf99d3c49ac8eb0e48bedc9c576")
    license_text = fetch(LPS+"LeePerrySmith_License.txt","LeePerrySmith_License.txt")
    assert b"Attribution 3.0" in license_text
    magic, version, length, jl, jtype = struct.unpack_from("<4sIIII",raw)
    assert magic==b"glTF" and version==2 and length==len(raw) and jtype==0x4E4F534A
    gltf = json.loads(raw[20:20+jl])
    bsize, btype = struct.unpack_from("<II",raw,20+jl)
    binary = memoryview(raw)[28+jl:]
    assert len(binary)==bsize and btype==0x004E4942
    mesh, = gltf["meshes"]
    prim, = mesh["primitives"]
    def array(index, ctype, dtype, width):
        field = gltf["accessors"][index]
        view = gltf["bufferViews"][field["bufferView"]]
        assert field["componentType"] == ctype
        unit = np.dtype(dtype).itemsize
        return np.ndarray((field["count"],width),dtype=dtype,buffer=binary,
                          offset=view.get("byteOffset",0)+field.get("byteOffset",0),
                          strides=(view.get("byteStride",width*unit),unit))
    xyz = array(prim["attributes"]["POSITION"],5126,"<f4",3)
    tri = array(prim["indices"],5123,"<u2",1).reshape(-1,3)
    return {"creator":"Lee Perry-Smith / Infinite-Realities", "title":"Infinite, 3D Head Scan", "format":"three.js r169 GLB",
            "page":"https://github.com/mrdoob/three.js/tree/r169/examples/models/gltf/LeePerrySmith",
            "asset_path":str(ARCHIVES/filename),"original_url":LPS+filename,"asset_sha256":sha256(raw).hexdigest(),
            "included_terms":"CC BY 3.0", "local_attribution":str(ARCHIVES/"LeePerrySmith_License.txt"),
            **measures(xyz.astype(float),tri)}


def main():
    ARCHIVES.mkdir(parents=True,exist_ok=True)
    result = {"purpose":"Source and topology qualification only. No hidden eye depths scored, fitted, or used to choose targets.",
              "scale":"Native coordinates only. Physical scale must be documented separately or report normalized units.",
              "artec":artec(),"lee_perry_smith":lee()}
    payload = json.dumps(result,indent=2,ensure_ascii=False)+"\n"
    (OUT/"HOLDOUT_SOURCES.json").write_text(payload,encoding="utf8",newline="\n")
    keep(ARCHIVES/"SOURCES.json",payload.encode())
    print("SOURCES_OK",[(k,result[k]["triangles"]) for k in ("artec","lee_perry_smith")])


if __name__ == "__main__":
    main()
