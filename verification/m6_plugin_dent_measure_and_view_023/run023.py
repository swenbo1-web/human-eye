"""Qualify 023 through the ordinary Codex client and the committed product stdio."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import shutil
import subprocess
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
for prior in ("m6_plugin_dent_repair_022", "m6_plugin_eye_summary_order_020"):
    sys.path.insert(0, str(HERE.parent / prior))
import run_022 as repair
import run020 as prior
from turns020 import run as run_turn

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023").resolve()
SOURCE = ROOT / "candidate/src"
CONTRACT = "60622654a3c5ead4e2fd0a5eb4822d787b6bd506:docs/M6_PLUGIN_DENT_MEASURE_AND_VIEW_023_TASK.md"
SESSION = "local-refine-023"
TOOL = repair.TOOL
SERVER = "human_eye"
BASE = repair.base
APP = prior.base
SETUP = prior.setup
PREVIOUS = SETUP.previous
PYTHON = BASE.PYTHON
RENDER_GROUPS = {
    "detail": ("front", "target_angle"), "portrait": ("portrait",),
    "complete": ("front", "target_angle", "portrait"),
}
SCORING = ("underfill", "overfill", "far", "same")
PROMPT = (
    "请用 Human Eye 实际查看当前角色眼周试稿，与修前比较。请看清眼下皮肤、下睑轮廓"
    "以及试稿对整张脸的影响。你可以用插件补看。先说明你实际在哪个视角看到了哪侧、哪个位置"
    "以及怎样变化，分不清就直接说。然后选保留、再试、撤回或暂不能决定中的一个，并解释理由。"
    "本次只选稿，不改网格，也不另存。"
)
WIND_PROMPT = (
    "请用 Human Eye 实际查看这份角色试稿。比较修前和当前状态的全脸与眼周，"
    "看看用户关心的右眼下皮肤、睑缘和脸颊过渡。请说你从各视角实际辨认到了什么，"
    "整脸是否有可辨变化，以及你建议保留、再试、撤回或暂不能决定。证据不够就说缺什么。"
    "只选稿，不改网格，也不另存。"
)
need, read, put, pin = BASE.require, BASE.read, BASE.put, BASE.pin
now = perf_counter_ns


def connect_helpers():
    repair.ROOT = repair.r1.ROOT = BASE.ROOT = ROOT
    repair.SOURCE = repair.r1.SOURCE = BASE.SOURCE = SOURCE
    repair.SESSION = repair.r1.SESSION = BASE.SESSION = SESSION
    SETUP.RUNTIME = APP.RUNTIME = ROOT / "runtime"
    SETUP.CYCLE = APP.CYCLE = ROOT.name


def product():
    marker = SOURCE.parent / "PRODUCT.json"
    seal = read(marker)
    actual = repair.verify_product(seal["commit"])
    need(actual == seal["product"], "Committed product identity changed")
    return actual


def stage_source(commit):
    dst = SOURCE.parent
    dst.mkdir(parents=True, exist_ok=False)
    source_archive = dst / "source.tar"
    subprocess.run(["git", "archive", "--format=tar", f"--output={source_archive}", commit,
        "human_eye_plugin", "human_eye_module1_operators", "pyproject.toml", "README.md",
        "human_eye_foveated_renderer.py", "human_eye_hook.py", "native_3d_spatial_scratchpad.py",
        "module_2_low_token_mcp_scene_bridge.py", "module_3_1_mcp_protocol_ipc_engine.py",
        "module_3_2_vlm_grounding_closed_loop_agent.py", "module_3_3_closed_loop_control_engine.py"],
        cwd=HERE.parents[1], check=True)
    SOURCE.mkdir()
    subprocess.run(["tar", "-xf", str(source_archive), "-C", str(SOURCE)], check=True)
    put(dst / "PRODUCT.json", {"commit": commit, "archive": pin(source_archive),
                               "product": repair.verify_product(commit)})


def own_copy(stamp, output):
    original = repair.checked(stamp)
    with original.open("rb") as inp, output.open("xb") as out:
        shutil.copyfileobj(inp, out)
    local = pin(output)
    need((stamp["sha256"], stamp["bytes"]) == (local["sha256"], local["bytes"]), "Owned archive copy changed")
    return local


def make_config(leaf, owner, row, source, support):
    cfg = repair.configure(leaf, owner, read(repair.checked(row["registration"])),
                           read(repair.checked(row["visual"])) if row.get("visual") else {},
                           source["identity"], support, editable=True)
    config = read(cfg)
    refine = config["local_refine"]
    if not row.get("visual"):
        del refine["visual"]
    if before := row.get("before"):
        copy = own_copy(before, leaf / "comparative.blend")
        refine["review_file"] = {"path": copy["path"], "sha256": copy["sha256"]}
        if row.get("arm") == "B":
            refine["visual"]["first_view_set"] = "complete"
    if measurement := row.get("measurement"):
        registration = read(repair.checked(measurement))
        if (reference := registration["reference"]) is not None:
            detached = leaf / "read_reference"
            detached.mkdir()
            snapshot = Path(reference["path"])
            frozen_blend = Path(reference["source_blend"])
            entry = pin(snapshot)
            need(entry["sha256"] == reference["sha256"], "Authorized reference changed")
            reference["path"] = own_copy(entry, detached / "surface.json")["path"]
            reference["source_blend"] = own_copy(pin(frozen_blend), detached / "source.blend")["path"]
        refine["measurement"] = registration
    out = leaf / "REVIEW_SERVICE.json"
    put(out, config)
    return out


def configure_app(leaf, work, owner, row, source, unused):
    reg = read(repair.checked(row["registration"]))
    repair.prepare_owner(owner, leaf, reg["object_name"])
    cfg = make_config(leaf, owner, row, source, configure_app.support)
    ledger = SETUP.new(leaf / "BUDGET.sqlite", row["id"], SETUP.CAP)
    wire = leaf / "service_wire"
    wire.mkdir()
    route = leaf / "SERVICE_WIRE.json"
    put(route, {"server": SERVER, "root": str(wire), "ledger": str(ledger), "cwd": str(SOURCE),
                "downstream": [str(PYTHON), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server",
                               "--config", str(cfg)],
                "environment": {name: "1" for name in
                    ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVER: PREVIOUS.command(work, route, (TOOL,))},
                  "ordinary": source, "scope": str(owner.workspace), "config": pin(cfg)})
    return binding, ledger


def view_request(view_set=None):
    args = {"op": "view_preview", "session_id": SESSION, "preview_ref": "current"}
    if view_set is not None:
        args["view_set"] = view_set
    return {"server": SERVER, "tool": TOOL, "args": args}


def role_frames(reply, dest=None):
    need(not reply["isError"], "Client got an error")
    frames = reply["content"]
    content = json.loads(frames[0]["text"])
    need(content["status"] == "preview_view", "Client did not see a draft")
    roles = [(view, state) for view in RENDER_GROUPS[content["view_set"]] for state in ("before", "preview")]
    need(len(content["images"]) == len(roles) and len(frames) == 1 + len(roles), "Incomplete MCP ImageContent")
    images = {}
    for seq, ((view, state), row) in enumerate(zip(roles, content["images"], strict=True), 1):
        need((row["view"], row["state"], row["content_index"]) == (view, state, seq), "Image role index mismatch")
        blob = frames[seq]
        raw = b64decode(blob["data"], validate=True)
        dimensions = repair.r1.read_dimensions(raw)
        geometry_key = ("base_geometry_sha256" if state == "before" else "evaluated_geometry_sha256")
        camera = row["camera"]
        expected = camera["full_resolution"]
        if crop := camera["crop"]:
            expected = [crop[2] - crop[0], crop[3] - crop[1]]
        need(blob["type"] == "image" and blob["mimeType"] == "image/png" and dimensions == expected
             and sha256(raw).hexdigest() == row["sha256"] and len(raw) == row["bytes"]
             and row["evaluated_geometry_sha256"] == content[geometry_key]
             and row["preview_ref"] == content["preview_ref"] == "current", "Draft pixel/source mismatch")
        if dest is not None:
            dest.mkdir(exist_ok=True)
            path = dest / (row["role"] + ".png")
            with path.open("xb") as stream:
                stream.write(raw)
            row = {**row, "file": pin(path)}
        images[row["role"]] = {**row, "dimensions": dimensions}
    for view in RENDER_GROUPS[content["view_set"]]:
        need(images[f"{view}_before"]["camera"] == images[f"{view}_preview"]["camera"], "View camera drift")
    return {"view_set": content["view_set"], "images": images, "payload_bytes": sum(r["bytes"] for r in images.values()),
            "body": {k: v for k, v in content.items() if k != "images"}}


def qualify_call(leaf, index, export):
    row = read(leaf / f"CLIENT_ACTION_{index:02}.json")
    qualified = role_frames(row["reply"], export)
    signatures = tuple(item["sha256"] for item in qualified["images"].values())
    matches = []
    for wire in leaf.glob("service_wire/*/OUT.jsonl"):
        with wire.open("rb") as src:
            for line in src:
                result = json.loads(line).get("result")
                if result and "content" in result and result == row["reply"]:
                    matches.append(pin(wire))
                    break
    need(len(matches) == 1, "Client image response did not match raw production stdio reply")
    return {**qualified, "ordinary_wire": matches[0], "hashes_in_order": signatures,
            "app_wait_ns": row["end_ns"] - row["begin_ns"]}


def open_raw_cell(app, work):
    opened = app.request("thread/start", {"model": SETUP.MODEL, "modelProvider": "nearest_study_chatgpt",
        "approvalPolicy": "never", "sandbox": "read-only", "cwd": str(work),
        "ephemeral": True, "allowProviderModelFallback": False, "experimentalRawEvents": True}, timeout_s=90)
    need(opened["model"] == SETUP.MODEL and opened["reasoningEffort"] == SETUP.EFFORT
         and opened["modelProvider"] == "nearest_study_chatgpt" and opened["thread"]["ephemeral"] is True
         and not opened["thread"]["turns"] and not opened["instructionSources"], "Raw observation changed thread settings")
    return opened


def app_setup(assets, source, raw=False):
    APP.configure = configure_app
    APP.run = run_turn
    if raw:
        APP.ctl.r1.open_cell = open_raw_cell
    APP.old.accounting.install(APP.metered, APP.ctl, APP.lifetimes, put)
    gui, support = SETUP.prepare_gui(assets)
    configure_app.support = support
    return gui, support, {"006": source}


def unusable(record):
    return APP.unusable(record) or record.get("observed_turn_submissions") is None


def app_attempt(leaf, row, spec, gui, support, probes=None):
    item = APP.metered.attempt(leaf, row, spec, gui, support, probes)
    if item.get("failure"):
        print(item["failure"], flush=True)
    return item


def qualification(path, name):
    spec = read(path)
    source = product()
    rows = spec["rows"]
    dst = ROOT / "runtime" / name
    dst.mkdir(parents=True, exist_ok=False)
    gui, support, app_spec = app_setup([r["asset"] for r in rows], source)
    results, catalogs, blocked = [], {}, False
    for row in rows:
        leaf = dst / row["id"]
        if blocked:
            results.append({"id": row["id"], "case": row["case"], "arm": row["arm"], "status": "unrun_custody"})
            continue
        item = app_attempt(leaf, row, app_spec, gui, support,
                           [view_request(), view_request("portrait")] if row["arm"] == "A" else [view_request()])
        outcome = {"id": row["id"], "case": row["case"], "arm": row["arm"],
                   "status": item["status"], "cell": pin(leaf/"RESULT.json")}
        blocked = unusable(item)
        if item["status"] == "pass" and not blocked:
            try:
                expected = "detail" if row["arm"] == "A" else "complete"
                views = [qualify_call(leaf, 1, leaf/"pixels_01")]
                if row["arm"] == "A":
                    views.append(qualify_call(leaf, 2, leaf/"pixels_02"))
                need(views[0]["view_set"] == expected, "Unexpected initial views")
                catalog = item["opened"]["catalog"]
                if row["arm"] in catalogs:
                    need(read(Path(catalog["path"])) == read(Path(catalogs[row["arm"]]["path"])), "Catalog drift")
                catalogs[row["arm"]] = catalog
                outcome.update(views=views, status="pass")
            except Exception:
                outcome.update(status="fail_binding", error=traceback.format_exc())
        elif blocked:
            outcome["status"] = "fail_custody"
        results.append(outcome)
        put(leaf/"QUALIFICATION.json", outcome)
    put(dst/"RESULT.json", {"plan": pin(path), "product": source["commit"], "catalogs": catalogs,
                           "rows": results, "started_model_turns": 0})


def live_measure(path, name):
    jobs = read(path)["rows"]
    source = product()
    out = ROOT / "runtime" / name
    out.mkdir(parents=True, exist_ok=False)
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {job["asset"]["sha256"]: job["id"] for job in jobs}
    support = gui.prepare()
    results = []
    for row in jobs:
        leaf = out / row["id"]
        leaf.mkdir()
        owner = None
        t0 = now()
        result = {"id": row["id"], "started_ns": t0, "status": "fail"}
        try:
            asset = row["asset"]
            repair.checked(asset)
            owner = gui.Owned(leaf / "native", asset, support,
                {"cycle_id": ROOT.name, "status": "available", "token": __import__("secrets").token_hex(16)})
            reg = read(repair.checked(row["registration"]))
            repair.prepare_owner(owner, leaf, reg["object_name"])
            cfg = make_config(leaf, owner, row, source, support)
            original = BASE.probe(owner, leaf, "BEFORE_MEASURE", reg["object_name"])
            with repair.r1.client(leaf / "ordinary", cfg, source["identity"]) as rpc:
                put(leaf / "TOOLS.json", rpc.rpc("tools/list", {}))
                region = BASE.observe(rpc, reg)
                put(leaf / "REGION_REF.json", region)
                measured, reply = repair.r1.raw_call(rpc, "measure", region_ref=region, measurement_detail="points")
                put(leaf / "MEASURE.json", measured)
                result.update(status="client_error" if reply["isError"] else measured["status"],
                              measure=pin(leaf/"MEASURE.json"), source=asset, pid=owner.pid)
            result["unchanged"] = (original == BASE.probe(owner, leaf, "AFTER_MEASURE", reg["object_name"])
                                   and not list((leaf/"delivery").glob("*.blend")))
            need(result["unchanged"], "Read-only measure changed scene geometry or wrote a draft")
        except Exception:
            result.update(status="fail", error=traceback.format_exc())
            print(result["error"], flush=True)
        finally:
            if owner is not None:
                try:
                    result["cleanup"] = repair.r1.closed_owner(owner)
                except Exception:
                    result.update(status="fail_custody", cleanup_error=traceback.format_exc())
            result["ended_ns"] = now()
            results.append(result)
            put(leaf/"RESULT.json", result)
        print(row["id"], result["status"], round((result["ended_ns"]-t0)/1e9, 3), flush=True)
        if result["status"] == "fail_custody":
            break
    put(out/"RESULT.json", {"plan": pin(path), "product": source["commit"], "rows": results, "model_sessions": 0})


def model_pilot(path, name):
    source = product()
    row = next(r for r in read(path)["rows"] if r["arm"] == "B" and r["case"] == "underfill")
    row = {**row, "prompt": ("用 Human Eye 看实际修前和当前稿，对比全脸和局部，说明"
                            "原图中眉眼、鼻和嘴是否在全脸画面内，以及主要表面颜色。只读图，不改网格。")}
    dst = ROOT/"runtime"/name
    dst.mkdir(parents=True, exist_ok=False)
    gui, support, app_spec = app_setup([row["asset"]], source, raw=True)
    result = app_attempt(dst/"pilot", row, app_spec, gui, support)
    put(dst/"RESULT.json", {"scope": "additional engineering route proof, not scored", "inputs": pin(path),
        "receipt": pin(dst/"pilot/RESULT.json"), "consumed": result["observed_turn_submissions"],
        "status": result["status"], "product": source["commit"]})


def formal(path, release, name, history=None):
    plan, gate = read(path), read(release)
    source = product()
    need(gate["status"] in {"pass", "partial"} and gate["plan"] == pin(path) and
         gate["product"] == source["commit"], "No current frozen scientific release")
    rows = plan["rows"]
    admitted = set(gate["admitted_cases"])
    need(admitted and (Counter(r["case"] for r in rows) ==
         Counter({**dict.fromkeys(SCORING, 2), "wind": 1})), "Formal denominator drift")
    dst = ROOT / "runtime" / name
    dst.mkdir(parents=True, exist_ok=False)
    put(dst/"RELEASE.json", {"plan": pin(path), "gate": pin(release), "commit": source["commit"], "at_ns": now()})
    gui, support, app_spec = app_setup([r["asset"] for r in rows if r["case"] in admitted], source, raw=True)
    app_spec["catalogs"] = gate["catalogs"]
    statuses, blocked = [], False
    previous_cells = {}
    if history is not None:
        archived = read(history)
        need(archived["actual_turns"] == 1, "The archived partial batch must have exactly the Wind turn")
        submitted, = [x for x in archived["slots"] if x["observed_turn_submissions"] == 1]
        old = read(repair.checked(submitted["receipt"]))
        need(submitted["case"] == "wind" and not unusable(old) and
             len(APP.ctl.prior.observed_transmit(Path(submitted["receipt"]["path"]).parent)) == 1,
             "Archived Wind turn was not uniquely consumed and closed")
        previous_cells = {submitted["id"]: {**submitted, "carried_from": pin(history)}}
    for row in rows:
        if row["id"] in previous_cells:
            outcome = previous_cells[row["id"]]
            statuses.append(outcome)
            put(dst/(row["id"]+"_STATUS.json"), outcome)
            continue
        outcome = {k: row[k] for k in ("id", "case", "arm")}
        outcome.update(status="unrun_custody" if blocked else "unrun_engineering", observed_turn_submissions=0)
        if not blocked and row["case"] in admitted:
            attempts = []
            for tried in (1, 2):
                leaf = dst / (row["id"] if tried == 1 else row["id"] + "_attempt_002")
                actual = app_attempt(leaf, row, app_spec, gui, support)
                attempts.append(pin(leaf/"RESULT.json"))
                blocked = unusable(actual)
                if blocked or actual["observed_turn_submissions"] != 0 or list(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                    break
            outcome.update(status=actual["status"], attempts=attempts, receipt=attempts[-1],
                           observed_turn_submissions=actual["observed_turn_submissions"])
        statuses.append(outcome)
        put(dst/(row["id"]+"_STATUS.json"), outcome)
    put(dst/"RESULT.json", {"release": pin(dst/"RELEASE.json"), "slots": statuses,
        "duration_ns": now()-read(dst/"RELEASE.json")["at_ns"],
        "actual_turns": sum(x["observed_turn_submissions"] == 1 for x in statuses), "paid_api_calls": 0})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("export", "qualify", "measure", "pilot", "formal"))
    cli.add_argument("--commit")
    cli.add_argument("--plan", type=Path)
    cli.add_argument("--release", type=Path)
    cli.add_argument("--generation")
    cli.add_argument("--history", type=Path)
    cli.add_argument("--candidate", choices=("candidate", "candidate_002", "candidate_003", "candidate_004", "candidate_005"), default="candidate_005")
    args = cli.parse_args()
    SOURCE = ROOT / args.candidate / "src"
    connect_helpers()
    if args.stage == "export":
        cli.error("export requires --commit") if not args.commit else stage_source(args.commit)
    else:
        if not args.plan or not args.generation or (args.stage == "formal" and not args.release):
            cli.error("run requires --plan and --generation, plus --release for formal")
        if args.stage == "qualify":
            qualification(args.plan, args.generation)
        elif args.stage == "pilot":
            model_pilot(args.plan, args.generation)
        elif args.stage == "measure":
            live_measure(args.plan, args.generation)
        else:
            formal(args.plan, args.release, args.generation, args.history)
