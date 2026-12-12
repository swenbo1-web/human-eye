"""Account for actual calls and files. The sampled working set is not a hard memory bound."""
from pathlib import Path
import base64
import json

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")


def read(path):
    return json.loads(path.read_bytes())


def work(scan):
    if not scan:
        return {}
    rays=scan.get("linear_sampling",{})
    return dict(faces=scan["considered_material_faces"],tests=scan["candidate_cell_face_tests"],
                proposals=scan["proposed_texels"],affected_native_faces=rays.get("native_faces"),
                rays=rays.get("ray_hits"),coverage=scan["visible_whole_footprints"])


def engineer(path):
    result=read(path)
    actions={}
    memory={}
    files={}
    for f in sorted(path.parent.glob("*.json")):
        row=read(f)
        if not isinstance(row,dict):
            continue
        if "rpc_id" in row:
            v=row.get("value",{})
            actions[f.stem]=dict(wall_ns=row["wall_ns"],png_bytes=sum(x["bytes"] for x in row["images"]),
                                 measured=work(v.get("footprint")) if isinstance(v,dict) else {})
        if "sampled_group_peak_bytes" in row:
            memory[f.stem]={k:row[k] for k in ("method","sampled_group_peak_bytes","failure")}
    if (path.parent/"SAVE.json").is_file():
        saved=read(path.parent/"SAVE.json")["value"]
        for label,name in saved.get("user_delivery",{}).get("links",{}).items():
            files[label]=Path(name).stat().st_size
    return dict(status=result["status"],wall_ns=result["wall_ns"],actions=actions,
                sampled=memory,user_package_bytes=files)


def app(path):
    result=read(path)
    actions=[]
    for f in sorted(path.parent.glob("CLIENT_ACTION_*.json")):
        item=read(f)
        images=[b for b in item["reply"]["content"] if b.get("type")=="image"]
        actions.append(dict(label=item["label"],wall_ns=item["end_ns"]-item["begin_ns"],
                            png_bytes=sum(len(base64.b64decode(b["data"])) for b in images)))
    return dict(status=result["status"],wall_ns=result["wall_ns"],actions=actions)


def main():
    result=dict(engineering={p.parts[-3]:engineer(p) for p in sorted(ROOT.glob("engineering/*/*/RESULT.json"))},
                app_preflight={p.parts[-2]:app(p) for p in sorted(ROOT.glob("consumer/p001/*/RESULT.json"))},
                cold={p.parts[-2]:{k:v for k,v in read(p).items() if k.endswith("_wall_s")}
                      for p in sorted(ROOT.glob("fixture/*/COLD_CHECK.json"))})
    for k,v in result["engineering"].items():
        print(k,round(v["wall_ns"]/1e9,3),
              [(a,round(c["wall_ns"]/1e9,3)) for a,c in v["actions"].items()
               if a in ("GALLERY","FORECAST","PREVIEW","DRAFT_ORIGINALS","SAVE")],
              v["sampled"]["WINDOW_MEMORY"]["sampled_group_peak_bytes"],
              sum(x["png_bytes"] for x in v["actions"].values()),sum(v["user_package_bytes"].values()))
    for k,v in result["app_preflight"].items():
        print(k,v["status"],round(v["wall_ns"]/1e9,3),len(v["actions"]),sum(x["png_bytes"] for x in v["actions"]))
    return result


if __name__=="__main__":
    import sys
    report=main()
    if "--seal" in sys.argv:
        path=ROOT/"checks/STAGE_COST.json"
        if path.exists():
            assert read(path)==report
        else:
            with path.open("xb") as f:
                f.write(json.dumps(report,indent=2).encode("ascii"))
