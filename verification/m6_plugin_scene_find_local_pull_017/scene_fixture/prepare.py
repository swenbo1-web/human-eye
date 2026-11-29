"""Seal 017 blind current assets separately from paired native and pixel truth."""

from hashlib import sha256
import argparse
import json
from pathlib import Path
import secrets
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene").resolve()
SECRET=ROOT/"private"
PUBLIC=ROOT/"public"
SOURCE=Path("D:/HumanEye/runs/M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002/published/ccfbf/current.blend")
SOURCE_SHA="91fa69bc6dc05fabae842c221f98d0803c2fbefad5d7d9ae69408a10033b2b05"
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
CONTRACT="ca4ba967818766c4f3db5f59fe365e6b19557f5a"


def pin(path):
    path=Path(path).resolve(strict=True)
    h=sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return dict(path=str(path),sha256=h.hexdigest(),bytes=path.stat().st_size)


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path,value):
    with Path(path).open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
    return pin(path)


def execute(stage,source,folder,plan):
    folder.mkdir(parents=True,exist_ok=False)
    before=pin(source)
    job=save(folder/"JOB.json",dict(**plan,input=before))
    cmd=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","2",before["path"],
         "--python-exit-code","23","--python",str(HERE/"scene_native.py"),"--",stage,job["path"],str(folder)]
    began=perf_counter_ns()
    with (folder/"PROCESS.log").open("xb") as log:
        p=subprocess.Popen(cmd,cwd=folder,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            returncode=p.wait(timeout=150)
        except subprocess.TimeoutExpired:
            p.kill()
            returncode=p.wait(timeout=10)
    saved=save(folder/"PROCESS.json",dict(input=before,command=cmd,job=job,pid=p.pid,exit_code=returncode,
               wall_ns=perf_counter_ns()-began,log=pin(folder/"PROCESS.log"),source_unchanged=before==pin(source)))
    if returncode or before!=pin(source):
        raise ValueError(f"Factory Blender failed: {saved['path']}")
    result=load(folder/"REPORT.json")
    assert result["pid"]==p.pid and result["input"]==before
    return result


def read_rgba(path):
    with Image.open(path) as image:
        if image.mode!="RGBA":
            raise ValueError("Require the registered full-color scene RGBA")
        return np.array(image)


def neutered_render(path):
    values=read_rgba(path)
    final=path.with_name(path.stem+"_neutral.png")
    with final.open("xb") as handle:
        Image.fromarray(values).save(handle,"PNG")
    with Image.open(final) as image:
        assert not image.info and np.array_equal(np.asarray(image),values)
    return pin(final)


def rect(a,box):
    x0,y0,x1,y1=box
    return a[y0:y1,x0:x1]


def matches_character(row,name):
    return row["hit"]==name and "source_triangle" in row


def inside_triangles(row,mask):
    return any(bool(mask[n]) for n in row.get("native_vertex_rows",()))


def inspect_view(name,frames,png,changed,plan):
    before,multi,hidden=frames
    body=name
    cameras=[r["camera"] for r in frames]
    assert cameras[0]==cameras[1]==cameras[2]
    result=dict(camera=cameras[0])
    out=cameras[0]["name"]
    back=np.asarray(cameras[0]["matrix_world"])[:3,2]
    for code in ("d1","d2"):
        registered=[r["native_rays"][code] for r in frames]
        support=changed[code]
        evidence=[]
        other=[]
        edges=[]
        for a,b,c in zip(*registered,strict=True):
            assert a["pixel"]==b["pixel"]==c["pixel"]
            if matches_character(a,body) and inside_triangles(a,support) and b["hit"]!=body:
                edges.append(dict(pixel=a["pixel"],before=a,after=b))
            if matches_character(a,body) and matches_character(b,body) and inside_triangles(b,support):
                diff=float(np.dot(np.asarray(a["xyz"])-b["xyz"],back))
                if abs(diff)>=plan["qualification"]["minimum_ray_depth"]:
                    result_row=dict(pixel=a["pixel"],away_from_camera_native_units=diff,
                         before=a,after=b,covered_first_hit=c)
                    if diff>0:
                        evidence.append(result_row)
                    else:
                        other.append(result_row)
        bound=before["windows"][code]
        ap,bp=(rect(p, bound) for p in png[:2])
        delta=np.abs(ap.astype(np.int16)-bp.astype(np.int16))
        changed_alpha=np.not_equal(ap[...,3]>=128,bp[...,3]>=128)
        result[code]=dict(projected_box=bound,mask_changed_pixels=int(np.count_nonzero(changed_alpha)),
              contrast_pixels=int(np.count_nonzero(delta[...,:3].max(axis=2)>=12)),
              displaced_matched_source_rays=evidence,other_signed_source_rays=other,
              removed_silhouette_source_rays=edges,
              visible_vertices_covered=sum(i["covered_first_hit"]["hit"]=="Object 02" for i in evidence))
    if out==plan["camera"][0]["name"]:
        fold_before,fold_multi,fold_hidden=(item["native_rays"]["fold"] for item in frames)
        assert all(a["pixel"]==b["pixel"] for a,b in zip(fold_before,fold_multi,strict=True))
        basis=[row for row in fold_before if matches_character(row,body)]
        qualified=[r for r in basis if not inside_triangles(r,changed["d1"]|changed["d2"])]
        normals=np.asarray([r["normal"] for r in qualified])
        cosine=float(np.min(normals@normals.T)) if len(qualified)>1 else 1.0
        fold=plan["fold_region"]["front"]
        before_fold,after_fold=(rect(p,fold).astype(np.int16) for p in png[:2])
        fold_max=int(np.abs(before_fold-after_fold).max())
        folds_visible=fold_max<=plan["qualification"]["fold_render_noise"]
        folded_unchanged=all(a["xyz"]==b["xyz"] and a["normal"]==b["normal"] for a,b in
                 zip(fold_before,fold_multi,strict=True) if a in qualified)
        result["fold"]=dict(scope=fold,bound_unchanged_front_rows=qualified,
                            angle_span_deg=float(np.degrees(np.arccos(np.clip(cosine,-1,1)))),
                            shape_and_normals_exact=folded_unchanged,native_fold_rgb_max_abs=fold_max,
                            rgb_within_noise=bool(folds_visible),
                            occluded_variant_logged=any(row["hit"]=="Object 02" for row in fold_hidden))
    return result


def qualify(plan,report_map,processes):
    start=perf_counter_ns()
    slots={r["state"]:r["id"] for r in plan["slots"]}
    order=[slots[s] for s in ("baseline","multi","covered")]
    objects=[report_map[s]["facts"]["character"] for s in order]
    assert len(set(objects))==1
    body=objects[0]
    original,damaged,covered=(np.load(SECRET/s/"native.npz",allow_pickle=False) for s in order)
    assert all(np.array_equal(original[k],damaged[k]) and np.array_equal(covered[k],damaged[k])
               for k in ("edges","loops","polys"))
    with np.load(SECRET/"build/DOMAIN.npz",allow_pickle=False) as native:
        frozen={k:native[k] for k in ("d1","d2")}
        support=frozen["d1"]|frozen["d2"]
        assert np.array_equal(damaged["local"],native["expected_local"])
        assert np.array_equal(damaged["local"],covered["local"])
        assert not (np.any(support!=np.any(damaged["local"]!=original["local"],axis=1)))
        assert np.array_equal(original["world"],native["original_world"])
    original.close()
    damaged.close()
    covered.close()
    normal_repeat=np.array_equal(read_rgba(SECRET/order[0]/"01.png"),read_rgba(SECRET/order[0]/"repeat.png"))
    observations={}
    private_by_slot={}
    for ident in order:
        raw=report_map[ident]
        native_files={k:pin(SECRET/ident/f"native.{k}") for k in ("json","npz")}
        images={row["camera"]["name"]:neutered_render(SECRET/ident/row["image"])
                for row in raw["facts"]["registered"]}
        private_by_slot[ident]=dict(native=native_files,images=images,frame_and_ray_receipt=pin(SECRET/ident/"REPORT.json"),
                                   asset=raw["input"],fresh_process=pin(SECRET/ident/"PROCESS.json"))
    for i,key in enumerate(plan["camera"]):
        data=[report_map[s]["facts"]["registered"][i] for s in order]
        pixels=[read_rgba(private_by_slot[s]["images"][key["name"]]["path"]) for s in order]
        observations[key["name"]]=inspect_view(body,data,pixels,frozen,plan)
    first=observations[plan["camera"][0]["name"]]
    terms=plan["qualification"]
    depth_counts=[len(row["d2"]["displaced_matched_source_rays"]) for row in observations.values()]
    passed=dict(repeat_normal_rgba_exact=bool(normal_repeat),
         visible_silhouette_front=(first["d1"]["mask_changed_pixels"]>=terms["silhouette_pixels"]
                              and len(first["d1"]["removed_silhouette_source_rays"])>=terms["minimum_matched_rays"]),
         interior_silhouette_front_unchanged=first["d2"]["mask_changed_pixels"]==0,
         interior_rgb_change_adequate=first["d2"]["contrast_pixels"]>=terms["rgb_pixels"],
         interior_two_or_more_bound_views=sum(n>=terms["minimum_matched_rays"] for n in depth_counts)>=2,
         internal_patch_occluded_in_all_qualified_views=all(
             row["d2"]["visible_vertices_covered"]==n for row,n in zip(observations.values(),depth_counts,strict=True)) and min(depth_counts)>0,
         fold_normal_and_multi_agree=first["fold"]["shape_and_normals_exact"] and first["fold"]["rgb_within_noise"]
            and first["fold"]["angle_span_deg"]>=terms["fold_normal_span_degrees"]
            and len(first["fold"]["bound_unchanged_front_rows"])>=terms["minimum_matched_rays"])
    collection=save(SECRET/"TRUTH.json",dict(status="pass" if all(passed.values()) else "fail",contract=CONTRACT,
            design=pin(SECRET/"DESIGN_FREEZE.json"),state_to_slot=slots,object=body,cases=private_by_slot,tests=passed,
            native_support_counts={k:int(v.sum()) for k,v in frozen.items()},
            native_domain=pin(SECRET/"build/DOMAIN.npz"),registered_observations=observations,
            process_count=len(processes),current_source=pin(SOURCE),wall_ns=perf_counter_ns()-start))
    if not all(passed.values()):
        return collection,None
    visible=save(PUBLIC/"PUBLIC.json",dict(status="qualified_current_only",common_camera=first["camera"],
          shared_views=[k["name"] for k in plan["camera"]],
          slots=[dict(id=row["id"],blend=private_by_slot[row["id"]]["asset"]) for row in plan["slots"]]))
    return collection,visible


def main(design):
    began=perf_counter_ns()
    ROOT.mkdir(parents=True,exist_ok=True)
    SECRET.mkdir()
    PUBLIC.mkdir()
    source=pin(SOURCE)
    assert source["sha256"]==SOURCE_SHA
    spec=load(design)
    spec["slots"]=[dict(id="u"+secrets.token_hex(6),state=name) for name in ("baseline","multi","covered")]
    seen=spec["slots"]
    # Separate public order and actual role, with the occluded save occurring last.
    frozen=save(SECRET/"DESIGN_FREEZE.json",dict(**spec,source=source,contract=CONTRACT,private_recipe=pin(design),
                rule_sources=[pin(HERE/"scene_native.py"),pin(HERE/"prepare.py")]))
    build=execute("build",SOURCE,SECRET/"build",spec)
    report={}
    process=[pin(SECRET/"build/PROCESS.json")]
    for row in sorted(seen,key=lambda r:r["id"]):
        ident=row["id"]
        report[ident]=execute("reopen",PUBLIC/ident/"current.blend",SECRET/ident,
           dict(camera=spec["camera"],fold_region=spec["fold_region"],character=build["facts"]["character"],
                repeat=row["state"]=="baseline"))
        process.append(pin(SECRET/ident/"PROCESS.json"))
    assert len({load(r["path"])["pid"] for r in process})==4
    spec["slots"]=sorted(seen,key=lambda r:r["id"])
    truth,public=qualify(spec,report,process)
    return save(SECRET/"RESULT.json",dict(status="pass" if public else "fixture_prerequisite_failed",
         source=source,old_asset_bytes_preserved=pin(SOURCE)==source,design=frozen,truth=truth,
         public=public,processes=process,wall_ns=perf_counter_ns()-began))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--design",type=Path,required=True)
    print(main(args.parse_args().design))
