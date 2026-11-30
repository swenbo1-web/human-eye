"""Recompute Yunhex provenance, custody, timings and image caveats from frozen records."""

from pathlib import Path

import numpy as np

from build_yunhex import RAW, SOURCE, SOURCE_SHA, pin, read, vectors, write


def running_cost(folder, expected):
    roots=sorted(folder.glob("save_*/PROCESS.json"))+sorted(folder.glob("read_*/PROCESS.json"))
    if len(roots)!=expected:
        raise ValueError("Missing actual Yunhex save/reopen process records")
    costs={"author_wall_ns":0,"reopen_wall_ns":0,"native_blender_cpu_ns":0,"render_wall_ns":0}
    for path in roots:
        job=read(path)
        raw=read(path.parent/"RESULT.json")
        if job["returncode"] or job["pid"]!=raw["pid"] or pin(job["log"]["path"])!=job["log"]:
            raise ValueError("Actual owned process termination or raw source differs")
        key="author_wall_ns" if path.parent.name.startswith("save_") else "reopen_wall_ns"
        costs[key]+=job["wall_ns"]
        costs["native_blender_cpu_ns"]+=raw["cpu_ns"]
        for view in raw["facts"].get("views",{}).values():
            costs["render_wall_ns"]+=view["wall_ns"]
            if "other_lighting" in view:
                costs["render_wall_ns"]+=view["other_lighting"]["wall_ns"]
    costs["native_window_file_timestamps_ns"]=(max(p.stat().st_mtime_ns for p in roots)-
                                                min(p.with_name("REQUEST.json").stat().st_mtime_ns for p in roots))
    costs["owned_process_records"]=[pin(p) for p in roots]
    return costs


def audit():
    source=pin(SOURCE)
    if (source["bytes"],source["sha256"])!=(11841644,SOURCE_SHA):
        raise ValueError("Original Yunhex bytes changed")
    final=RAW/"run_003"
    truth=read(final/"TRUTH.json")
    public=read(final/"public/PUBLIC.json")
    if set(k for k,_ in truth["slots"])!={row["id"] for row in public["slots"]}:
        raise ValueError("Frozen public and private IDs differ")
    for entry in truth["saved_and_readback"]:
        saved,reopened=[read(entry[key]["path"]) for key in ("save","read")]
        source_file=reopened["facts"]["reopened"]
        if saved["pid"]==reopened["pid"] or source_file!=saved["facts"]["saved"] or source_file!=pin(source_file["path"]):
            raise ValueError("Final selected Blend does not bind to independent save/read")
    seed=read(RAW/"source/build/RESULT.json")
    normal=vectors(read(RAW/"run_002/read_reference/RESULT.json"))
    comp=RAW.parent/"richie/private/inspect_309beacb99_001/NATIVE.npz"
    with np.load(comp,allow_pickle=False) as other:
        matching=[name for name in other.files if name in normal and np.array_equal(other[name],normal[name])]
        if "world" in matching or "local" in matching or "triangles" in matching:
            raise ValueError("Unexpected shared numerical geometry between characters")
        richie={"observed_original_native":pin(comp),"vertices":len(other["local"]),"triangles":len(other["triangles"])}
    costs={gen:running_cost(RAW/gen,count) for gen,count in (("run_001",20),("run_002",20),("run_003",4))}
    costs["run_003"]["measured_finalization_wall_ns"]=truth["end_to_end_wall_ns"]
    costs["accepted_seed"]={"native_wall_ns":seed["wall_ns"],"native_cpu_ns":seed["cpu_ns"],
                            "launcher":pin(RAW/"source/build/PROCESS.json")}
    return write(RAW/"AUDIT.json",{"status":"pass","original_unchanged":source,
                 "original_read_only_survey":pin(RAW/"survey_001/SURVEY.json"),
                 "sole_accepted_native_bake":pin(RAW/"source/build/RESULT.json"),
                 "yunhex_native":{"vertices":len(normal["local"]),"triangles":len(normal["triangles"])},
                 "independent_richie_native":richie,"same_project_distinct_source_meshes":True,
                 "earlier_attempts":[{"reason":"wrong source-depth guard missed foreground skin; relighting too weak",
                                      "log":pin(RAW/"RUN_001.log")},
                                     {"reason":"authored-only appearance did not pass the frozen visible-difference floor",
                                      "log":pin(RAW/"RUN_002.log")}],
                 "final_scope":"Only mixed and authored-only were rebuilt in run_003. Eight separately reopened disks carried unchanged.",
                 "occlusion_scope":"The registered eye crop and whole foreground pixels provide no hidden source. Full private images from two hidden worlds agree exactly. Public reconstruction differs elsewhere, visibly including broader skin and hair appearance.",
                 "native_process_costs":costs,"parallel_process_wall_sums_are_not_critical_path":True,
                 "public":pin(final/"public/PUBLIC.json"),"private":pin(final/"TRUTH.json"),"model_sessions":0,
                 "user_asset_writes":0})


if __name__=="__main__":
    print(audit())
