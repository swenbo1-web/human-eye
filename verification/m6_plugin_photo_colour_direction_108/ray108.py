"""Full-subject orthographic Z-test from registered triangles. No product import or private truth."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import sys
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent/"fixture"))
from context108 import ROOT,pin,read,exact,rgb,public


def z_hits(camera,mesh,xy):
    world=mesh["world"]
    pts=mesh["points"].astype(float) @ world[:3,:3].T+world[:3,3]
    basis=np.linalg.inv(np.asarray(camera["world_camera"]))
    px=pts @ basis[:3,:3].T+basis[:3,3]
    dim=camera["full_resolution"][0]
    px[:,:2]=dim*(px[:,:2]/camera["scale"]*[1,-1]+.5)
    faces=mesh["faces"]
    tri=px[faces]
    low,high=tri[:,:,:2].min(1),tri[:,:,:2].max(1)
    mask=((low<=xy.max(0))&(high>=xy.min(0))).all(1)
    depth=np.full(len(xy),-np.inf)
    collision=np.zeros(len(xy),bool)
    hits=np.full(len(xy),-1)
    weights=np.zeros((len(xy),3))
    for f in np.nonzero(mask)[0]:
        valid=np.where(((xy>=low[f])&(xy<=high[f])).all(1))[0]
        if not valid.size:
            continue
        a,b,c=tri[f]
        # Signed 2-D areas, with both front and back facing triangles admitted.
        def area(p,q):
            return (p[...,0]-xy[valid,0])*(q[...,1]-xy[valid,1])-(p[...,1]-xy[valid,1])*(q[...,0]-xy[valid,0])
        coeff=np.stack([area(b,c),area(c,a),area(a,b)],axis=1)
        if abs(coeff[0].sum())<1.e-14:
            continue
        coeff/=coeff.sum(1)[:,None]
        z=coeff @ tri[f,:,2]
        keep=(coeff.min(1)>=-1e-9)&(z<0)
        near=np.abs(depth[valid]-z)<1.e-10
        collision[valid[keep&near]]=True
        front=keep&(z>depth[valid])&~near
        idx=valid[front]
        collision[idx]=False
        depth[idx]=z[front]
        hits[idx]=f
        weights[idx]=coeff[front]
    assert not collision.any() and (hits>=0).all()
    xyz=np.einsum("ijk,ij->ik",pts[faces[hits]],weights)
    field=np.einsum("ijk,ij->ik",mesh["uv"].reshape(-1,3,2)[hits],weights)
    return hits,xyz,field


def linear(a):
    a=a/255.
    return np.where(a>.04045, ((a+.055)/1.055)**2.4,a/12.92)


def caller_uv(mesh, camera, faces, xy):
    # Blender's stored camera basis is only approximately orthonormal.
    # Separately reproduce the registered axis-dot pixel convention.
    matrix=np.asarray(camera["world_camera"])
    points=mesh["points"][mesh["faces"][faces]].astype(float)
    world=points @ mesh["world"][:3,:3].T+mesh["world"][:3,3]
    delta=(world-matrix[:3,3])@matrix[:3,:2]
    plane=(delta*[1,-1]/camera["scale"]+.5)*camera["full_resolution"][0]
    v=plane-xy[:,None,:]
    r=v[:,[1,2,0]]
    areas=(v[:,:,0]*r[:,:,1]-v[:,:,1]*r[:,:,0])[:,[1,2,0]]
    coeff=areas/areas.sum(1)[:,None]
    return np.einsum("ijk,ij->ik",mesh["uv"].reshape(-1,3,2)[faces],coeff)


def find_image(check,local):
    ref=Path(check["path"])
    if ref.is_file():
        return exact(check)
    for p in local.rglob("*.png"):
        if p.stat().st_size==check["bytes"] and pin(p)["sha256"]==check["sha256"]:
            return p
    raise ValueError(check["sha256"])


def reconstruct(name,label):
    folder=ROOT/"engineering"/label/"texture"
    receipt=read(folder/"FORECAST.json")["value"]
    proof=receipt["photo_direction_research"]
    detail=exact(proof["detail"])
    data=read(detail)
    inp=[exact(q["source"]) for q in read(folder/"INDEPENDENT_INPUTS.json")]
    registry=read(inp[-1])
    scene=read(folder/"ARMED.json")["local_refine"]["skin_appearance"]
    atlas=rgb(exact(public(name)[1]["colour_source"]["current"]["image"]))
    hh,ww=atlas.shape[:2]
    with np.load(inp[0],allow_pickle=False) as archive:
        mesh={k:archive[k] for k in ("faces","points","materials","world","uv")}
    columns={tuple(r["texel_top_left"]):i for i,r in enumerate(data["rows"])}
    assert len(columns)==len(data["rows"])
    subject=np.asarray([atlas[y,x] for x,y in columns],dtype=int)
    assert np.array_equal(subject,data["current"])
    step=np.array([r["delta_rgb"] for r in data["rows"]])
    doses=linear(subject+step)-linear(subject)
    charts=[]
    result=dict(physical=proof["detail"],views={},coverage="Every recorded pixel. Independent all-triangle ray on registered subject.")
    render=read(detail.with_name("RENDER_RESULT.json"))["frames"]
    for k,role in enumerate(("front","oblique")):
        view=data["views"][role]
        camera=registry["views"][role]["camera"]
        raw=view["samples"]
        x,y,f=np.asarray([r[:3] for r in raw],int).T
        xy=np.stack([x,y],axis=1)+.5
        actual,world,uv=z_hits(camera,mesh,xy)
        assert np.array_equal(f,actual)
        assert set(f)<=set(scene["writable_polygons"]) and (mesh["materials"][f]==scene["material_slot"]).all()
        duv=abs(uv-np.asarray([r[4] for r in raw])).max()
        dpos=np.linalg.norm(world-np.asarray([r[3] for r in raw]),axis=1).max()*scene["units_m"]
        assert duv<=2**-20 and dpos<=2e-6
        role_name=("front","target_angle")[k]
        file=find_image(render[role_name]["candidate"],folder)
        frames=[]
        for ref,stage in zip([inp[1+k],file,inp[4+k]],["source","candidate","registered_reference"]):
            image=rgb(ref)
            assert sha256(image.tobytes()).hexdigest()==data["sources"][role]["rgb_sha256"][stage]
            frames.append(image[y,x].astype(float))
        assert np.array_equal(np.stack(frames,axis=1),[r[6] for r in raw])
        H=np.zeros((len(raw),len(columns)))
        M=np.zeros((len(raw),3))
        max_weight_error=0.
        inverse_ray_error=0.
        projected=caller_uv(mesh,camera,f,xy)
        assert abs(projected-uv).max()<=2**-20
        known_taps=0
        records=np.array([r[5] for r in raw])
        for n,(u,v) in enumerate(projected):
            xx,yy=u*ww-.5,(1.-v)*hh-.5
            ax,ay=uv[n,0]*ww-.5,(1.-uv[n,1])*hh-.5
            assert (int(xx),int(yy))==(int(ax),int(ay))
            original={(int(i),int(j)):a for i,j,a in records[n]}
            for i in (int(xx),int(xx)+1):
                for j in (int(yy),int(yy)+1):
                    weight=(1.-abs(i-xx))*(1.-abs(j-yy))
                    max_weight_error=max(max_weight_error,abs(weight-original[i,j]))
                    inverse_ray_error=max(inverse_ray_error,abs((1.-abs(i-ax))*(1.-abs(j-ay))-original[i,j]))
                    if (i,j) in columns:
                        q=columns[i,j]
                        assert int(f[n]) in data["rows"][q]["native_faces"]
                        H[n,q]=weight
                    else:
                        known_taps+=1
                    M[n]+=linear(atlas[j,i])*weight
        assert max_weight_error<1.e-7
        full=M*(linear(frames[1])/linear(frames[0])-1)
        expected=H@doses
        denom=(expected**2).sum(0)
        gain=np.divide((expected*full).sum(0),denom,out=np.zeros(3),where=denom>0)
        raw_gaps=full-expected
        calibrated_gaps=full-expected*gain
        if proof["eligible"]:
            for c,info in enumerate(data["inverse"]["channels"]):
                registered=info["response"][k]
                if registered["gain"] is not None:
                    assert abs(registered["gain"]-gain[c])<1.e-6
        charts.append(H)
        def rms(residual):
            return np.sqrt((residual**2).mean(axis=0)).tolist()
        result["views"][role]=dict(rows=len(H),real_faces=len(set(f)),known_taps=known_taps,
            max_inverse_vs_declared_weight=inverse_ray_error,
            max_ray_position_error_m=dpos,max_uv_error=duv,max_weight_error=max_weight_error,
            first_response_uncalibrated_rms=rms(raw_gaps),fitted_residual_rms=rms(calibrated_gaps),
            excitation_squared=denom.tolist(),model_pixel="Point sampling; aggregate residual includes AA, lighting and byte encoding.")
    for h,role in zip([*charts,np.vstack(charts)],["front","oblique","joint"]):
        stamp=data["inverse"]["sampling"][role]
        assert np.array_equal(stamp["support"],(h>0).sum(0))
        # Conditioning H.T@H squares the condition number. Check H directly.
        rank=int(np.linalg.matrix_rank(h))
        assert rank==stamp["rank"]
        if rank==h.shape[1]:
            assert abs(np.linalg.cond(h)-stamp["condition"])<1e-5
        else:
            assert stamp["condition"] is None
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("case")
    cli.add_argument("label")
    cli.add_argument("--record",action="store_true")
    args=cli.parse_args()
    data=reconstruct(args.case,args.label)
    target=ROOT/"intake"/("RAYS_"+args.case+".json")
    if args.record:
        with target.open("x") as file:
            json.dump(data,file,indent=2,allow_nan=False)
    if target.exists():
        assert read(target)==data
    print(args.case,[(k,r["rows"],r["max_ray_position_error_m"],r["max_weight_error"]) for k,r in data["views"].items()])
