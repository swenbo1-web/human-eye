"""Capture frozen M6-022 lanes through a normal editable Human Eye stdio server."""
from __future__ import annotations

import argparse
from base64 import b64decode
from copy import deepcopy
from hashlib import new as digest_for_git, sha256
import json
from pathlib import Path
import secrets
import subprocess
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "m6_plugin_local_refine_entry_021_r1"))
import run_r1 as r1

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022").resolve()
SOURCE = ROOT / "candidate/src"
PRIOR = ROOT.parent / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1"
PRIOR_SEAL = "2431b56bbc0b83281ae56577212a56ec2ae605a1bfd2f94672527aa146f6213b"
FACE_ADMISSION = "c5a99b8a53250e0a2e0ff010b6014cc98e475105f7203298ad94b8cdfd51ff3a"
SESSION = "local-refine-022"
base = r1.base
TOOL = r1.TOOL
r1.ROOT = base.ROOT = ROOT
r1.SOURCE = base.SOURCE = SOURCE
r1.SESSION = base.SESSION = SESSION
read, put, pin, require = base.read, base.put, base.pin, base.require

REGISTRATION_FIELDS = {
    "object_name", "source_triangle", "source_polygon", "source_vertices",
    "source_corner_loops", "barycentric", "point_world", "view_direction_outward",
    "visibility_ray", "hard_regions", "transition_vertices", "max_radius_m", "units_m", "frame",
}

STRENGTH = "light"


def checked(ref):
    path = Path(ref["path"]).resolve(strict=True)
    require(pin(path) == ref, f"Frozen input changed: {path}")
    return path


def prior_receipt(relative):
    seal = PRIOR / "RAW_INVENTORY.json"
    require(pin(seal)["sha256"] == PRIOR_SEAL, "Parent M6-021-R1 seal changed")
    row, = [x for x in read(seal)["files"] if x["relative"] == relative]
    path = PRIOR / relative
    exact = pin(path)
    require(exact["sha256"] == row["sha256"] and exact["bytes"] == row["bytes"],
            f"Frozen prior file changed: {relative}")
    return path, exact


def wind_files():
    private = ROOT / "fixture_wind"
    private.mkdir(exist_ok=True)
    result = {}
    for name in ("before.blend", "REGISTRATION.json", "VISUAL.json"):
        origin, origin_ref = prior_receipt("fixture/" + name)
        destination = private / name
        if not destination.exists():
            with destination.open("xb") as out:
                out.write(origin.read_bytes())
        ref = pin(destination)
        require(ref["sha256"] == origin_ref["sha256"], "The local Wind fixture differs from the archived bytes")
        result[name] = ref
    return result


def inputs_for(case):
    if case == "wind":
        f = wind_files()
        return {"asset":f["before.blend"], "registration":f["REGISTRATION.json"], "visual":f["VISUAL.json"]}
    folder = ROOT / "fixture_face"
    member = folder / case
    return {"asset":pin(member / "input.blend"), "registration":pin(member / "REGISTRATION.json"),
            "visual":pin(folder / "VISUAL.json")}


def verify_product(commit):
    """The ordinary child must import the product bytes in the independently exported Git tree."""
    git = ["git", "-C", str(REPO)]
    head = subprocess.check_output([*git, "rev-parse", commit + "^{commit}"], text=True).strip()
    require(head == commit, "The complete fixed product commit is required")
    out = subprocess.check_output([*git, "ls-tree", "-rz", head])
    tree = {}
    for entry in out.split(b"\x00"):
        if not entry:
            continue
        record, name = entry.split(b"\t", 1)
        _, kind, blob = record.decode("ascii").split()
        if kind == "blob":
            tree[name.decode("utf8")] = blob
    algorithm = subprocess.check_output([*git, "rev-parse", "--show-object-format"], text=True).strip()
    identity = base.get_identity()
    expected = {x["path"]: x["sha256"] for x in identity["source_files"]}
    expected["pyproject.toml"] = pin(SOURCE / "pyproject.toml")["sha256"]
    for name,digest in expected.items():
        source = checked({"path": str((SOURCE/name).resolve(strict=True)), "sha256": digest,
                          "bytes":(SOURCE/name).stat().st_size})
        require(source.is_relative_to(SOURCE), "Product runtime source is outside its exact export")
        blob = source.read_bytes()
        expected_blob = digest_for_git(algorithm, f"blob {len(blob)}\0".encode("ascii") + blob).hexdigest()
        require(expected_blob == tree.get(name), f"Product runtime source does not match Git: {name}")
    return {"commit": head, "module_count":len(expected), "identity":identity}


def validate_lane_fixtures(lane):
    asset, registration, visual = (checked(lane[k]) for k in ("asset","registration","visual"))
    require(asset.suffix == ".blend" and asset.is_relative_to(ROOT), "Native input isn't owned")
    reg = read(registration)
    require(set(reg) == REGISTRATION_FIELDS and set(reg["hard_regions"]) == {"lower_lid","contralateral_eye"},
            "Trusted scope must contain only the registered visible geometry and named protection")
    config = read(visual)
    require(set(config) == {"size","views"} and set(config["views"]) == {"front","target_angle","portrait"},
            "Visual config isn't a fixed registered studio")
    return reg,config


def freeze(group, commit):
    ROOT.mkdir(parents=True, exist_ok=True)
    product = verify_product(commit)
    _,catalog_pin = prior_receipt("runtime/primary_002/TOOLS.json")
    if group == "wind":
        cases = [("wind_repair", "repair_dent", "wind", False)]
    else:
        cases = [("face_lift", "lift_dent","damaged", False), ("face_repair", "repair_dent","damaged", False),
                 ("face_normal", "repair_dent","normal", True)]
    inputs = {kind: inputs_for(kind) for kind in {k for _,_,k,_ in cases}}
    admission = None
    if group == "face":
        admitted = ROOT / "fixture_face/QUALIFIED.json"
        admission = pin(admitted)
        qualification = read(admitted)
        require(admission["sha256"] == FACE_ADMISSION and qualification["status"] == "pass"
                and qualification["matching_faces_and_scope"] is True
                and qualification["private_reference_opened"] is False, "Face public admission pin failed")
        require(all(inputs[k]["visual"] == qualification["visual"]
                    and all(inputs[k][prop] == qualification["cases"][k][prop] for prop in ("asset","registration"))
                    for k in ("damaged","normal")), "Proposed Face lane differs from independent frozen inputs")
        shape_regs = [read(checked(inputs[k]["registration"])) for k in ("damaged","normal")]
        stable = REGISTRATION_FIELDS - {"point_world","barycentric"}
        require(all(shape_regs[0][k] == shape_regs[1][k] for k in stable),
                "The Face controls do not share the same public registration contract")
    lanes = {}
    for label,algorithm,kind,control in cases:
        lane = {**deepcopy(inputs[kind]), "method":algorithm, "strength":STRENGTH, "normal_control":control}
        validate_lane_fixtures(lane)
        lanes[label] = lane
    path = ROOT / ("WIND_PLAN.json" if group == "wind" else "FACE_PLAN.json")
    put(path, {"cycle":ROOT.name, "product":product, "catalog":catalog_pin, "public_face_admission":admission, "lanes":lanes,
               "frozen_plan":{"group":group, "ordered_lanes":[x[0] for x in cases], "additional_model_calls":0,
                              "setup only":"normal/reference scoring files never enter the product configuration"}})
    print(json.dumps(pin(path), ensure_ascii=False))


def configure(folder, owner, reg, visual, identity, support, *, editable):
    output = folder / "delivery"
    output.mkdir(exist_ok=True)
    config = {"schema_version":"1.0","enabled":True,"observe_on_prompt":False,
              "project_root":str(SOURCE), "state_file":str(folder/"LIVE_STATE.json"),
              "audit_file":str(folder/"LIVE_AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
              "request_budget_s":95.0, "expected_identity":{"source_sha256":identity["source_sha256"]},
              "blender":{"host":owner.host,"port":owner.port,"timeout_s":90.0}}
    if editable:
        copy = pin(owner.workspace / "input.blend")
        config["local_refine"] = {"workspace":str(folder), "input_blend":copy["path"], "input_sha256":copy["sha256"],
            "session_id":SESSION, "output_root":str(output), "registration":reg, "visual":visual,
            "reopen":{"blender_path":support["blender"]["path"], "blender_sha256":support["blender"]["sha256"]}}
    out = folder / ("LIVE_EDITABLE.json" if editable else "LIVE_BASELINE.json")
    put(out, config)
    return out


def prepare_owner(owner, folder, name):
    # Change only this process's optional auto-save preference and editing mode. The
    # probe never calculates or applies a repair and has no access to score inputs.
    code = (
        "import bpy,json,os\n"
        f"o=bpy.context.scene.objects[{name!r}]\n"
        "assert o.type=='MESH' and o.visible_get()\n"
        "opened_mode=o.mode\n"
        "if opened_mode!='OBJECT':\n"
        " assert bpy.context.view_layer.objects.active==o and opened_mode=='SCULPT'\n"
        " bpy.ops.object.mode_set(mode='OBJECT')\n"
        "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
        "bpy.context.view_layer.update()\n"
        "print(json.dumps({'pid':os.getpid(),'source':bpy.data.filepath,'mode_before':opened_mode,'mode':o.mode}))\n"
    )
    base.gui_qa(owner,"HOST_ADMISSION",code,folder)


def approval_view(rpc, folder, draft, review, visual):
    query = review["visual"]
    require(query == {"op":"view_preview","session_id":SESSION,"preview_ref":draft["preview_ref"],"view_set":"detail"},
            "Returned visual follow-up isn't a directly usable approved draft request")
    result, response = r1.raw_call(rpc, **query)
    require(not response["isError"] and result["status"]=="preview_view"
            and result["preview_ref"]==draft["preview_ref"], "Ordinary approved view did not bind this draft")
    require(all(result[k]==draft[k] for k in ("base_geometry_sha256","evaluated_geometry_sha256")),
            "The visible draft source differs from the measured preview")
    expected = [(view,state) for view in ("front","target_angle") for state in ("before","preview")]
    visible = {i for i,block in enumerate(response["content"]) if block["type"]=="image"}
    images = {}
    require(len(result["images"])==len(visible)==len(expected), "Missing real PNG attachments")
    for (view,state), item in zip(expected,result["images"],strict=True):
        i = item["content_index"]
        require(i in visible and item["role"]==f"{view}_{state}" and item["state"]==state and item["view"]==view,
                "Wrong candidate PNG role")
        visible.remove(i)
        block = response["content"][i]
        img = b64decode(block["data"],validate=True)
        pose = visual["views"][view]
        camera = item["camera"]
        x0,y0,x1,y1 = pose["crop"]
        geometry = draft["base_geometry_sha256" if state=="before" else "evaluated_geometry_sha256"]
        require(block["mimeType"]=="image/png" and sha256(img).hexdigest()==item["sha256"] and len(img)==item["bytes"]
                and r1.read_dimensions(img)==[x1-x0,y1-y0] and camera["crop"]==pose["crop"]
                and camera["scale"]==pose["scale"] and item["evaluated_geometry_sha256"]==geometry,
                "Actual PNG or fixed camera/source evidence differs from its frame")
        path = folder / ("VIEW_" + item["role"] + ".png")
        with path.open("xb") as out:
            out.write(img)
        images[item["role"]] = {"png":pin(path),"camera":camera,"source_digest":geometry}
    require(not visible and all(images[k+"_before"]["camera"]==images[k+"_preview"]["camera"]
                                for k in ("front","target_angle")), "One received image was unmatched or shifted")
    if worker := result["work"]["worker"]:
        r1.check_render_process(worker)
    clock = read(rpc.folder/f"{rpc.sequence:03}_CLOCK.json")
    receipt = {"preview_ref":result["preview_ref"],"images":images,"native_work":result["work"],
               "wall_ns":clock["received_ns"]-clock["start_ns"],"wire_bytes":clock["rx_bytes"],
               "png_bytes":sum(x["png"]["bytes"] for x in images.values())}
    put(folder/"VIEW.json",receipt)
    return receipt


def stage(rpc, owner, folder, lane, reg, visual):
    name, method = reg["object_name"],lane["method"]
    original = base.probe(owner,folder,"BEFORE",name)
    region = base.observe(rpc,reg)
    put(folder/"REGION_REF.json",region)
    binding = {**base.scope_request(region,reg),"goal":method}
    bound, envelope = r1.raw_call(rpc,"bind",**binding)
    put(folder/"BOUND.json",bound)
    if envelope["isError"]:
        unchanged = base.probe(owner,folder,"AFTER_BIND_REFUSAL",name)==original
        require(unchanged and not list((folder/"delivery").glob("*.blend")),"Refused binding changed the native source")
        return {"status":"registration_refused","binding_reason":bound}
    small = {"scope_ref":bound["scope_ref"],"edit":method,"strength":lane["strength"]}
    if method == "lift_dent":
        small["direction"] = "surface_outward"
    draft, envelope = r1.raw_call(rpc, "preview", **small)
    put(folder/"PREVIEW.json",draft)
    if envelope["isError"] or draft.get("status") == "no_repair":
        unchanged = base.probe(owner,folder,"AFTER_ABSTENTION_OR_REFUSAL",name)==original
        require(unchanged and not list((folder/"delivery").glob("*.blend")),"Refused preview changed the native source")
        if envelope["isError"]:
            return {"status":"preview_refused","preview_reason":draft}
        return {"status":"no_repair","preview":draft}
    require(draft["status"]=="previewed" and draft["base_geometry_sha256"]==bound["base_geometry_sha256"]
            and draft["maximum_displacement_mm"]>0,"The preview is neither a qualified stroke nor an abstention")
    actual = base.probe(owner,folder,"ACTIVE_PREVIEW",name)
    require(actual["evaluated"]!=original["evaluated"] and actual["base"]==original["base"], "The actual layer did not deform the source")
    review = base.edit(rpc,"review",preview_ref=draft["preview_ref"])
    put(folder/"REVIEW.json",review)
    require(review["preview_ref"]==draft["preview_ref"] and
            review["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],"Geometry verification changed draft")
    shown = approval_view(rpc,folder,draft,review,visual)
    contact = review["checks"]["status"]
    if contact != "pass" or lane["normal_control"]:
        if contact != "pass":
            base.bad(rpc,folder,"REFUSED_PHYSICAL_SAVE","commit","required_checks_"+contact,
                     **base.commit_request(draft,review,"dent-022-unsafe"))
        revert = base.edit(rpc,"revert",preview_ref=draft["preview_ref"])
        put(folder/"REVERT.json",revert)
        require(revert["base_evaluated_geometry_exact"] and base.probe(owner,folder,"AFTER_REVERT",name)==original
                and not list((folder/"delivery").glob("*.blend")),"Ineligible candidate did not revert exactly")
        return {"status":"unexpected_normal_preview" if lane["normal_control"] else "required_checks_refused",
                "preview":draft,"review":review,"view":shown,"revert":revert}
    op = "dent-022-" + ("repair" if method=="repair_dent" else "lift")
    args = base.commit_request(draft,review,op)
    saved = base.edit(rpc,"commit",**args)
    put(folder/"COMMIT.json",saved)
    require(saved["status"]=="saved" and saved["preview_ref"]==draft["preview_ref"]
            and saved["operation_id"]==op and saved["reopen"]=="verification_pending"
            and all(saved[k]==draft[k] for k in ("base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256")),
            "Actual delivery does not bind to this reviewed difference")
    path = Path(saved["path"]).resolve(strict=True)
    file = pin(path)
    require(path.parent == (folder/"delivery").resolve(strict=True)
            and file["sha256"] == saved["saved_sha256"] and list(path.parent.glob("*.blend"))==[path], "Unexpected saved artifact")
    require(base.probe(owner,folder,"AFTER_SAVE",name)==actual, "Save moved the active output")
    return {"status":"saved", "preview":draft,"review":review,"view":shown,"save_receipt":saved,"delivery":file,"operation_id":op,
            "vertices":bound["vertex_count"]}


def verify_after_close(rpc, folder, result, reg, owner_pid):
    op = result["operation_id"]
    proof = r1.verify_result(rpc,folder,"FIRST",op)
    require(proof["status"]=="verified" and proof["verified"] is True and proof["saved"] is True
            and not proof["save_reapplied"] and not proof["verification_cache_hit"]
            and proof["save_receipt"]==result["save_receipt"], "Independent product reopen did not verify saved artifact")
    reopened, process = (proof["verification"][name] for name in ("readback","process"))
    draft = result["preview"]
    require(process["pid"]==reopened["pid"]!=owner_pid and process["exit_code"]==0 and process["process_reaped"]
            and process["private_profile_removed"] and not process["forced"]
            and reopened["object"]==reg["object_name"] and reopened["layer"]==draft["layer"]
            and reopened["frame"]==reg["frame"] and reopened["units_m"]==reg["units_m"]
            and reopened["evaluated_point_count"]==result["vertices"] and all(reopened["checks"].values())
            and reopened["evaluated_geometry_sha256"]==reopened["restored_geometry_sha256"]==draft["evaluated_geometry_sha256"]
            and reopened["base_geometry_sha256_from_zero_weight"]==draft["base_geometry_sha256"]
            and reopened["shape_key_coordinate_sha256"]==draft["shape_key_coordinate_sha256"],
            "Independent process, native source or chosen editable shape does not match")
    require(pin(Path(result["delivery"]["path"]))==result["delivery"],"Verified file changed")
    return proof


def run(plan_path, case, generation):
    require(generation.isascii() and generation.replace("_","").replace("-","").isalnum(), "Invalid exclusive generation")
    parent = ROOT / "runtime" / generation
    parent.mkdir(parents=True,exist_ok=False)
    at = perf_counter_ns()
    plan = read(plan_path)
    outcome, owner = {"status":"fail","case":case,"started_ns":at,"plan":pin(plan_path),"model_sessions":0}, None
    try:
        lane = plan["lanes"][case]
        reg,visual = validate_lane_fixtures(lane)
        product = verify_product(plan["product"]["commit"])
        require(product==plan["product"],"Loaded product differs from pinned standalone export")
        identity = product["identity"]
        put(parent/"SOURCE_IDENTITY.json",identity)
        gui = base.load_owner()
        gui.ASSET_SHAS = {lane["asset"]["sha256"]:case}
        support = gui.prepare()
        owner = gui.Owned(parent/"native",lane["asset"],support,
                          {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        prepare_owner(owner,parent,reg["object_name"])
        off = configure(parent,owner,reg,visual,identity,support,editable=False)
        with r1.client(parent/"ordinary_disabled",off,identity) as quiet:
            baseline = quiet.rpc("tools/list",{})["tools"]
            require(baseline==read(checked(plan["catalog"]))["unarmed"],"022 changed the standard unarmed tool catalog")
        cfg = configure(parent,owner,reg,visual,identity,support,editable=True)
        with r1.client(parent/"ordinary",cfg,identity) as rpc:
            tools = rpc.rpc("tools/list",{})["tools"]
            extra, = [row for row in tools if row["name"]==TOOL]
            require([x for x in tools if x["name"]!=TOOL]==baseline and "repair_dent" in json.dumps(extra,ensure_ascii=False),
                    "The native repair is missing from the same ordinary tool catalog")
            put(parent/"TOOLS.json",{"normal":tools,"unarmed":baseline})
            stage_result = stage(rpc,owner,parent,lane,reg,visual)
        owner_pid = owner.pid
        outcome["gui_closed"] = r1.closed_owner(owner)
        owner = None
        phases = ["ordinary_disabled","ordinary"]
        outcome.update(stage_result)
        if outcome["status"] == "saved":
            with r1.client(parent/"ordinary_reconnect",cfg,identity) as post:
                outcome["verification"] = verify_after_close(post,parent,stage_result,reg,owner_pid)
            phases.append("ordinary_reconnect")
            outcome["status"] = "verified"
        outcome["client_sessions"] = {phase:pin(parent/phase/"CLOSED.json") for phase in phases}
    except Exception:
        outcome["stage_before_error"] = outcome["status"]
        outcome["status"] = "fail"
        outcome["error"] = traceback.format_exc()
        print(outcome["error"],flush=True)
    finally:
        if owner is not None:
            try:
                outcome["gui_closed"] = r1.closed_owner(owner)
            except Exception:
                outcome["gui_cleanup_failure"] = traceback.format_exc()
                outcome["status"] = "fail"
        outcome["ended_ns"] = perf_counter_ns()
        put(parent/"CALL_COSTS.json",{"calls":r1.costs(parent),"full_wall_ns":outcome["ended_ns"]-at})
        put(parent/"RESULT.json",outcome)
    print(outcome["status"],flush=True)
    return outcome["status"] != "fail"


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    cli = p.add_subparsers(dest="command",required=True)
    plan = cli.add_parser("freeze",help="Pin candidate and public inputs before any ordinary edits")
    plan.add_argument("group",choices=("wind","face"))
    plan.add_argument("commit")
    call = cli.add_parser("run",help="Execute one frozen lane through its private ordinary host")
    call.add_argument("plan",type=Path)
    call.add_argument("case",choices=("wind_repair","face_lift","face_repair","face_normal"))
    call.add_argument("generation")
    args = p.parse_args()
    if args.command=="freeze":
        freeze(args.group,args.commit)
    else:
        raise SystemExit(0 if run(args.plan,args.case,args.generation) else 1)

