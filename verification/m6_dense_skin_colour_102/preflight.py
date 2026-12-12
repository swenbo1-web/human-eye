"""Full, uncut Artec scan and 4K texture. No ordinary trial or new delivery."""
from pathlib import Path
import io
import json
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image

sys.dont_write_bytecode=True
from source import load, seam_check, digest, CENTRE, HERE, HISTORY

PRODUCT="144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
BLENDER="D:/Tools/blender5.2/blender.exe"
OUT=Path("D:/HumanEye/runs/M6-PLANNING-DENSE-COLOUR-102")
BOX=[970,538,1032,601]


def check_index(uv, screen):
    centre_uv=uv[CENTRE].astype(float).mean(0)
    centre=np.floor(np.array([centre_uv[0],1.-centre_uv[1]])*4096).astype(int)
    assert list(centre)==[2305,1386]
    cells=[(int(centre[0])+dx,int(centre[1])+dy) for dy in range(-8,9) for dx in range(-8,9) if dx*dx+dy*dy<=64]
    # Sparse UV index plus a directly enumerated all-triangle bound for every queried texel.
    pix=uv.astype(float)*4096
    pix[:,:,1]=4096-pix[:,:,1]
    d=4096./(1<<20)
    lower=np.nextafter(pix.min(1)-d,-np.inf)
    upper=np.nextafter(pix.max(1)+d,np.inf)
    xmin,ymin=(centre-8).tolist()
    xmax,ymax=(centre+9).tolist()
    candidates=np.flatnonzero((lower[:,0]<=xmax)&(upper[:,0]>=xmin)&(lower[:,1]<=ymax)&(upper[:,1]>=ymin))
    pairs=[]
    for x,y in cells:
        def includes(mins,maxs):
            return (mins[:,0]<=x+1)&(maxs[:,0]>=x)&(mins[:,1]<=y+1)&(maxs[:,1]>=y)
        ids=candidates[includes(lower[candidates],upper[candidates])]
        assert np.array_equal(ids,np.flatnonzero(includes(lower,upper)))
        pairs.extend((x,y,int(face)) for face in ids)
    # Fixed physical control region from the registered front view, independent of atlas ownership.
    roi=(screen.mean(1)-[1001.,569.])
    permission=np.flatnonzero((roi**2).sum(1)<=27**2).tolist()
    assert 0<len(permission)<=256
    return dict(texels=cells,pairs=pairs,permission=permission,candidate_count=len(candidates))


def run(tmp):
    brief,jpg,world,faces,raw,mapping,owner,cameras=load()
    seams=seam_check(jpg,raw,owner)
    assert seams["top_origin"]["mean_seam_mae"] < seams["bottom_origin"]["mean_seam_mae"]
    uv=raw[mapping]
    uv[:,:,1]=1-uv[:,:,1]
    cam=cameras["front"]
    pose=np.array(cam["world_camera"])
    xy=720+((world-pose[:3,3])@pose[:3,:3])[:,:2]*[1,-1]*1440/cam["scale"]
    idx=check_index(uv,xy[faces])
    job=dict(views=cameras,scene=str(HISTORY/"HISTORICAL.blend"),box=BOX,**idx)
    (tmp/"face.jpg").write_bytes(jpg)
    (tmp/"job.json").write_text(json.dumps(job))
    np.savez(tmp/"input.npz",world=world,faces=faces,uv=uv)
    src=tmp/"src"
    archive=subprocess.check_output(["git","archive","--format=zip",PRODUCT,"human_eye_plugin"])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        z.extractall(src)
    result=subprocess.run([BLENDER,"-b","--factory-startup","--disable-autoexec","-t","3",
                          "--python-exit-code","13","-P",str(HERE/"scene.py"),"--",str(tmp)],
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=170,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert result.returncode==0,result.stdout.decode(errors="replace")[-1600:]
    output=json.loads((tmp/"scene.json").read_bytes())
    data=np.asarray(Image.open(tmp/"decoded.png").convert("RGB"))
    from hashlib import sha256
    assert sha256(data.tobytes()).hexdigest()==output["decoded_sha256"]
    assert digest(HISTORY/"HISTORICAL.blend")==brief["pose_sha256"]
    OUT.mkdir(exist_ok=True)
    originals={}
    for view in cameras:
        file=tmp/(view+".png")
        target=OUT/(file.stem+"-"+digest(file)[:14]+".png")
        if not target.exists():
            with target.open("xb") as stream:
                stream.write(file.read_bytes())
        assert digest(file)==digest(target)
        originals[view]=dict(path=target.as_posix(),sha256=digest(file))
    return dict(source=brief,orientation=seams,source_diagnostics_720=originals,
                baseline=PRODUCT,scope="Offline full scene colour eligibility only. No plugin trial, no new write privilege.",
                permission=idx["permission"],fixed_probe=dict(xy=[2305,1386],radius=8,texels=len(idx["texels"]),front_box=BOX),
                full_box_comparisons=len(faces)*len(idx["texels"]),indexed_box_comparisons=len(faces)+idx["candidate_count"]*len(idx["texels"]),
                indexed_triangles=idx["candidate_count"],candidate_pairs=len(idx["pairs"]),reopen=output)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="m6-102-proof-") as folder:
        result=run(Path(folder))
    (HERE/"QUALIFICATION.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    print(result["reopen"])
