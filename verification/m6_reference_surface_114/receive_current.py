"""Read only six direct pins per released current case. No service or label access."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FROZEN = "fb16b21f0707454f03642b40efd3897817875f31"
PINS = ("PROFILE", "OBSERVATION", "LIVE", "NATIVE", "OWNER_STDOUT", "SEAL")
LOCKED = {
    "reference_snapshot.py":"380b58b5175c3227058baf7434793ed543cb448fb9b96e09e5e624e8aad99289",
    "reference_neighbourhood.py":"e14bca3f921535ea895cde312ea1eb46de62202de541b57b8da2e94988f76355",
    "_strip_geometry.py":"383ae7cd979218cfacb239532dc991e34aae1bea43785ecd425efe848f95e78d",
    "current_point_handoff.py":"83736beb8b97acd525b23ea482978da17e2c42d1a4a188ba6c4424c97ee5f9af",
    "registered_strip.py":"39629d5faed418836e1a50dadd95d744edeb5f49b5bc408255cee11486318f98",
    "local_refine_current_point.py":"cde27b58b1fe8aa50ea1ef34c3a00fbc3c23767917ddaf63d0aaa8baab6e3760",
}


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def h(raw):
    return sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def unique(pairs):
    obj = dict(pairs)
    require(len(obj)==len(pairs),"duplicate_key")
    return obj


def decode(data):
    return json.loads(data,object_pairs_hook=unique)


def save(path, raw):
    with path.open("xb") as out:
        out.write(raw)
    require(path.read_bytes()==raw,"write_drift")
    return dict(name=path.name,bytes=len(raw),sha256=h(raw))


def runtime():
    source = ROOT/"human_eye_plugin"
    for name, key in LOCKED.items():
        require(h((source/name).read_bytes())==key,"changed_runtime")
    require(h((HERE/"score_points.py").read_bytes())==
            "8b1a7607ea5a6f7fcf2c260f201da60a48be7fb2432698c16763d00421759f2d","changed_scoring")
    sys.path.insert(0,str(ROOT))
    from human_eye_plugin.reference_snapshot import open_snapshot
    from human_eye_plugin.reference_neighbourhood import analyse_current, review_summary
    for module in (m for m in sys.modules if m.startswith("human_eye_plugin.")):
        require(Path(sys.modules[module].__file__).resolve().is_relative_to(source),"mixed_runtime")
    return open_snapshot,analyse_current,review_summary


def direct(scope, pin):
    path = Path(pin["path"])
    require(path.is_absolute() and path.resolve(strict=True).is_relative_to(scope)
            and path.is_file() and path.stat().st_size == pin["bytes"] <= 8_000_000,"scope")
    raw = path.read_bytes()
    require(h(raw)==pin["sha256"] and len(raw)==pin["bytes"],"fingerprint")
    return raw


def snapshot(scope, pins, box):
    """Never follow paths inside the six receipts, including the registration."""
    raw = {k:direct(scope,pins[k]) for k in PINS}
    docs = {k:decode(v) for k,v in raw.items() if k!="NATIVE"}
    std, seal = docs["OWNER_STDOUT"],docs["SEAL"]
    obs, live, profile = docs["OBSERVATION"],docs["LIVE"],docs["PROFILE"]
    for key in ("observation","live","seal"):
        require(std[key]==pins[key.upper()] and (key=="seal" or std[key]==seal[key]),"different_stdout")
    for item in (seal,obs,live,profile):
        require(item["writes"]==0 and item["geometry_edit_authorized"] is False
                and item["read_only"] is True,"not_read_only")
    require(std["status"]==obs["status"]==seal["status"] and
            live["tool_calls"]==2 and live["selection"]==box==obs["request"]["region_xyxy_px"]
            and obs["registration"]==seal["registration"] and obs["execution_authority"] is False,
            "different_query")
    require(obs["current"]["native"]["sha256"]==pins["NATIVE"]["sha256"] and
            obs["current"]["native"]["bytes"]==pins["NATIVE"]["bytes"],"different_mesh")
    if obs["status"]=="unknown":
        require(obs["point"] is None and profile["point"] is None and profile["status"]=="unknown",
                "unexpected_substitution")
    else:
        require(obs["status"]=="observed" and obs["point"] is not None,"missing_selection")
    return dict(profile=raw["PROFILE"],observation=raw["OBSERVATION"],live=raw["LIVE"],
                native=raw["NATIVE"],profile_sha256=pins["PROFILE"]["sha256"],
                live_sha256=pins["LIVE"]["sha256"],region_xyxy_px=box,
                binding_sha256=live["binding_sha256"]),docs


def consume(case, pins, box, scope, functions, pilot):
    open_snapshot, analyse_current, review_summary = functions
    snap, docs = snapshot(scope,pins,box)
    obs = docs["OBSERVATION"]
    prof = docs["PROFILE"]
    info = dict(id=case, pins={k:pins[k]["sha256"] for k in PINS}, m4_status=obs["status"],
                m6_status=prof["status"], binding=snap["binding_sha256"])
    start = time.perf_counter_ns()
    if pilot:
        if obs["status"]=="observed":
            _, points = open_snapshot(**snap)
            info["checked_points"]=len(points)
        else:
            info["checked_points"]=0
        return info,None
    detail = analyse_current(**snap)
    info["elapsed_ns"]=time.perf_counter_ns()-start
    require(detail["writes"]==0 and detail["geometry_edit_authorized"] is False
            and all(detail[k] is None for k in ("repair_boundary","target_surface","strength_mm",
                                               "repair_direction")), "unrequested_repair")
    count = len(detail["stations"])
    if obs["status"]=="unknown":
        require(count==0,"fallback")
    info.update(checked_points=count, context=review_summary(detail))
    if count:
        points = [r["point"] for r in prof["profile"]["stations"]] if "profile" in prof else [prof["point"]]
        require(len(points)==count,"changed_profile_size")
        info["points"]=[{k:p[k] for k in ("pixel","triangle","ordered_vertices","barycentric")} for p in points]
    return info,detail


def run(path, key, scope, output, pilot=False):
    functions=runtime()
    index_raw=path.read_bytes()
    require(h(index_raw)==key,"unexpected_index")
    index=decode(index_raw)
    require(index["box"]==[144,144,496,496] and bool(index.get("engineering_only",False))==pilot,
            "unexpected_plan")
    output.mkdir(exist_ok=False)
    started=time.perf_counter_ns()
    receipt=dict(schema="m6.context_replay.v1",index=key,frozen=FROZEN,method=LOCKED,
                 driver=h(Path(__file__).read_bytes()),pilot=pilot,added_tool_calls=0,writes=0,
                 cases={},errors={},unissued=[])
    for seq,(case,pins) in enumerate(index["cases"].items()):
        if not isinstance(pins,dict) or not all(k in pins for k in PINS):
            receipt["unissued"].append(case)
            continue
        try:
            row,detail=consume(case,pins,index["box"],scope,functions,pilot)
            if detail is not None:
                row["detail"]=save(output/f"{seq:04d}.json.gz",gzip.compress(encode(detail),mtime=0))
            receipt["cases"][case]=row
        except (ValueError, TypeError, KeyError, OSError, ArithmeticError, RuntimeError) as exc:
            receipt["errors"][case]=dict(type=type(exc).__name__, reason=str(exc)[:120])
    receipt["elapsed_ns"]=time.perf_counter_ns()-started
    pin=save(output/"RECEIPT.json",encode(receipt))
    print(json.dumps(dict(pin=pin, cases=len(receipt["cases"]),unissued=len(receipt["unissued"]),
                          errors=len(receipt["errors"]),checked=sum(r["checked_points"] for r in
                                                                   receipt["cases"].values()))))


if __name__=="__main__":
    require(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==6
            and sys.argv[5] in ("formal","pilot"),"python -IB receive_current.py INDEX SHA ROOT OUT MODE")
    run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]).resolve(strict=True),Path(sys.argv[4]),
        sys.argv[5]=="pilot")
