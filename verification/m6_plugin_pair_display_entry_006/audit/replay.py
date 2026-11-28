"""Run the installed MCP output paths against an immutable engine-return fixture."""
from __future__ import annotations

import argparse
from base64 import b64decode
from contextlib import nullcontext
from copy import deepcopy
import importlib
import importlib.util
import io
import json
import math
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns as now


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


f = load("_pair_display_entry_freeze", HERE/"freeze.py")
ROOT, pin, check, read, require, save = f.ROOT, f.pin, f.check, f.read, f.require, f.save
A_PINS = ROOT.parent/"M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
B_PINS = ROOT/"candidate/PINS.json"
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
BASELINE = f.SOURCE


def install(path):
    doc = read(path)
    arm = doc["arm"]
    entry = Path(arm["command_prefix"][-1]).resolve(strict=True)
    launch_ref = doc.get("launcher")
    if launch_ref:
        require(check(launch_ref).resolve() == entry, "launcher reference differs")
    boot = load("_pair_display_entry_bootstrap", entry)
    proof = boot.validate_binding(expected_python=sys.executable)
    require(proof["source_sha256"] == arm["source_sha256"] and proof["identity"]["distribution_version"] == arm["version"],
            "installed qualification identity drifted")
    sys.path.insert(0, proof["module_root"])
    boot.verify_imported_runtime(proof)
    prod = importlib.import_module("human_eye_plugin.live_spatial_mcp")
    service = importlib.import_module("human_eye_plugin.live_service")
    identity, origins = boot.verify_imported_runtime(proof)
    return prod, service.RequestBudgetError, {"installation": pin(path), "proof": proof, "identity": identity,
         "mcp_source": pin(Path(origins[prod.__name__]))}


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=True)


def body(packet):
    value = packet.get("result") or {}
    for block in value.get("content", []):
        if block["type"] == "text":
            return json.loads(block["text"])
    return None


def measurement(value):
    return value["facts"]["surface_proximity"]["value"]


def exact_only_mm(base_packet, entered_packet, expected):
    base, entered = deepcopy(base_packet), deepcopy(entered_packet)
    text_a, = base["result"]["content"]
    text_b, = entered["result"]["content"]
    a, b = json.loads(text_a["text"]), json.loads(text_b["text"])
    value = measurement(b)
    shown = value.pop("distance_mm")
    require(type(shown) is type(expected) and shown == expected, "wrong original display numeric type/value")
    require(canonical(a) == canonical(b), "non-display factual change")
    text_a["text"], text_b["text"] = a, b
    require(canonical(base) == canonical(entered), "non-display wire envelope changed")


class StubEngine:
    """A test fixture at observe's return boundary. No host work is performed."""
    def __init__(self, value, error_cls, expired_at=None):
        self.value, self.error_cls, self.expired_at = value, error_cls, expired_at
        self.calls, self.checkpoints = [], []

    def _request_budget(self):
        return nullcontext()

    def _check_request_budget(self, stage, **kwargs):
        self.checkpoints.append({"stage": stage, **kwargs})
        if stage == self.expired_at:
            raise self.error_cls("expired", stage)

    def observe(self, session_id, **args):
        self.calls.append({"session_id": session_id, "arguments": args, "same_return_object_id": id(self.value)})
        return self.value


def execute(product, error_cls, raw, value, *, expected_observes=1, expired_at=None, more=None):
    """Exercise the actual ordinary stdio codec and handler over in-memory streams."""
    frozen = canonical(value)
    engine = StubEngine(value, error_cls, expired_at=expired_at)
    outbound = io.StringIO()
    begin = now()
    stream = raw + (more or b"")
    product.run_stdio_mcp_server(engine, input_stream=io.BytesIO(stream), output_stream=outbound)
    elapsed = now()-begin
    visible = outbound.getvalue()
    require(len(engine.calls) == expected_observes, "encoding caused an extra observe call")
    require(canonical(value) == frozen, "MCP encoded by mutating the engine-return/cache object")
    return {"wire_packets": [json.loads(line) for line in visible.splitlines()],
            "wire_text": visible, "input_bytes": len(stream), "output_bytes": len(visible.encode("utf8")),
            "engine_observe_calls": engine.calls, "request_budget_checkpoints": engine.checkpoints,
            "cached_object_unchanged": True, "wall_ns": elapsed, "cache_object_before": frozen}


def encode(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"


def with_args(req, edit):
    result = deepcopy(req)
    edit(result["params"]["arguments"])
    return result


def with_value(value, edit):
    result = deepcopy(value)
    edit(result)
    return result


def with_m(value, m):
    return with_value(value, lambda data: measurement(data).update(distance_m=m))


def make_controls(req, sample):
    query = lambda arguments: arguments["query"]
    clone = lambda func: with_args(req, func)
    facts = lambda value: value["facts"]["surface_proximity"]
    bool_result = with_m(sample, True)
    unknown = with_value(sample, lambda b: facts(b).update(status="unknown", value=None, reason="unsupported"))
    failed = with_value(sample, lambda b: b.update(status="unknown"))
    partial = with_value(sample, lambda b: b.update(status="partial"))
    swapped = with_value(sample, lambda b: b["binding"]["objects"].reverse())
    mismatched = with_value(sample, lambda b: b["binding"]["objects"][0].update(name="Wrong"))
    preexisting = with_value(sample, lambda b: measurement(b).update(distance_mm=99.0))
    with_id = clone(lambda a: query(a)["objects"].__setitem__(0, {"id": sample["binding"]["objects"][0]["object_id"]}))
    duplicate = clone(lambda a: query(a)["objects"].__setitem__(1, deepcopy(query(a)["objects"][0])))
    nearest = clone(lambda a: a.update(query={"mode": "surface_nearest", "objects": [query(a)["objects"][0]]},
                                       session_id="boundary-nearest", include_image=False))
    directory = clone(lambda a: a.update(query={"mode": "directory"}, include_image=False))
    short = {**req, "params": {"name": SHORT, "arguments": {"target": query(req["params"]["arguments"])["objects"][0]}}}
    malformed = clone(lambda a: query(a).update(focal_id="Wrong"))
    largest = sys.float_info.max
    controls = [
        ("zero", req, with_m(sample, 0.), 0., 1, None),
        ("negative_signed_zero", req, with_m(sample, -0.), -0., 1, None),
        ("smallest_positive_binary64", req, with_m(sample, math.nextafter(0.,1.)), 4.94e-321, 1, None),
        ("under_one_mm", req, with_m(sample, .00025), .25, 1, None),
        ("largest_safe_product", req, with_m(sample, largest/1001), largest/1001*1000, 1, None),
        ("overflow_decimal_integer_text", req, with_m(sample, largest), str(int(largest)*1000), 1, None),
        ("whole_number", req, with_m(sample, 7), 7000, 1, None),
        ("boolean_rejected_for_display", req, bool_result, None, 1, None),
        ("negative_rejected_for_display", req, with_m(sample, -1.), None, 1, None),
        ("original_nonfinite_encoder_error", req, with_m(sample, math.nan), None, 1, None),
        ("unknown_fact", req, unknown, None, 1, None),
        ("is_error_reply", req, failed, None, 1, None),
        ("measured_among_partial_facts", req, partial, .31640625*1000, 1, None),
        ("preexisting_mm_not_changed", req, preexisting, None, 1, None),
        ("source_binding_reverse", req, swapped, None, 1, None),
        ("source_binding_mismatch", req, mismatched, None, 1, None),
        ("id_selector", with_id, sample, None, 1, None),
        ("duplicate_requested_names", duplicate, sample, None, 1, None),
        ("ordinary_nearest_mode", nearest, sample, None, 1, None),
        ("directory_mode", directory, sample, None, 1, None),
        ("short_named_tool", short, sample, None, 1, None),
        ("strict_original_query_error", malformed, sample, None, 0, None),
        ("deadline_before_task_publication", req, sample, None, 1, "before_task_publication"),
        ("deadline_before_stdio_write", req, sample, None, 1, "before_stdio_write"),
    ]
    return controls


def scan_request(threshold, detail):
    args = {"session_id": "scan-edge", "query": {"mode": "surface_scan", "threshold_m": threshold},
            "include_image": False}
    if detail is not None:
        args["response_detail"] = detail
    return {"jsonrpc": "2.0", "id": "scan", "method": "tools/call", "params": {"name": OBSERVE, "arguments": args}}


def scan_controls(product, error_cls, frozen):
    suite = load("_pair_display_entry_scan_fixture", check(frozen["threshold_fixture_helper"]))
    controls = []
    for kind, gap, threshold, expected in (
        ("below", 1., math.nextafter(1.,0.), 0), ("equal", 1., 1., 1),
        ("above", 1., math.nextafter(1.,math.inf), 1), ("zero_touching", 0., 0., 1),
        ("tiny_equal", 2.**-500, 2.**-500, 1),
    ):
        diagnostics = {}
        packet = suite.packet_for([suite.triangle("a",0.), suite.triangle("b",gap)], threshold)
        engine = suite.surface_scan_result(packet, suite.SpatialSceneCache(), suite.NOOP, diagnostics=diagnostics)
        require(engine["status"] == "complete" and engine["coverage"]["measured_match"] == expected,
                "real scan reducer threshold membership changed")
        require(engine["threshold_m"] == threshold and len(engine["matches"]) == expected, "scan provenance mismatch")
        if expected:
            require(engine["matches"][0]["distance_m"] == gap, "stock scan raw distance changed")
        modes = {}
        for detail in (None, "brief", "full"):
            key = detail or "omitted"
            result = execute(product,error_cls,encode(scan_request(threshold,detail)),engine)
            published, = result["wire_packets"]
            data = body(published)
            require(data["threshold_m"] == threshold and data["coverage"] == engine["coverage"],
                    "scan display changed original threshold/coverage")
            if detail == "full":
                require(canonical(data) == canonical(engine), "full scan differs from stock source read")
            else:
                require(data["display_encoding"] == "surface-scan-task-table-v1"
                        and data["match_columns"] == ["object_a", "object_b", "object_a_ref", "object_b_ref",
                                                      "distance_m", "distance_mm"]
                        and len(data["matches"]) == expected, "stock brief membership or format drifted")
                if expected:
                    match, = data["matches"]
                    require(match[4] == gap and match[5] == gap*1000
                            and data["objects"][match[2]]["name"] == match[0]
                            and data["objects"][match[3]]["name"] == match[1], "wrong old scan brief member or units")
            modes[key] = result
        require(modes["omitted"]["wire_text"] == modes["brief"]["wire_text"], "default scan view differs from brief")
        controls.append({"case": kind, "engine": engine, "diagnostics": diagnostics, "modes": modes})
    source = deepcopy(controls[1]["engine"])
    source["matches"][0]["distance_m"] = sys.float_info.max
    shown = execute(product, error_cls, encode(scan_request(1.,"brief")), source)
    overflow = body(shown["wire_packets"][0])["matches"][0][5]
    require(type(overflow) is str and overflow == str(int(sys.float_info.max)*1000), "scan overflow format changed")
    require(body(execute(product,error_cls,encode(scan_request(1.,"full")),source)["wire_packets"][0]) == source,
            "full scan with large source number changed")
    reject = execute(product,error_cls,encode(scan_request(True,"brief")),source,expected_observes=0)
    require(reject["wire_packets"][0]["result"]["isError"], "stock scan boolean threshold unexpectedly accepted")
    fallback = deepcopy(controls[1]["engine"])
    # This is seen only at the output boundary and exercises the stock brief exception path.
    fallback["matches"][0]["objects"][0].pop("id")
    fallback_wire = execute(product,error_cls,encode(scan_request(1.,"brief")),fallback)
    require(body(fallback_wire["wire_packets"][0]) == fallback, "old scan unsupported brief fallback changed")
    return {"thresholds": controls, "synthetic_large_m": shown, "invalid_threshold_stock_error": reject,
            "unsupported_brief_falls_back_to_stock_full": fallback_wire}


def worker(arm, pins, frozen_path, raw_out):
    product, error_cls, installation = install(pins)
    frozen = read(frozen_path)
    records = {}
    for row in frozen["rows"]:
        frames = row["frames"]
        req, original, displayed = [b64decode(frames[key], validate=True)
                                    for key in ("request_b64","service_b64","prior_visible_b64")]
        data = body(json.loads(original))
        actual = execute(product, error_cls, req, data)
        candidate, = actual["wire_packets"]
        if arm == "A":
            require(actual["wire_text"].encode("ascii").rstrip(b"\r\n") == original.rstrip(b"\r\n"),
                    "old real stdio bytes differ on archived input")
        else:
            exact_only_mm(json.loads(original), candidate, row["distance_mm"])
            prior = json.loads(displayed) if row["arm"] == "B" else None
            if prior:
                require(actual["wire_text"].encode("ascii").rstrip(b"\r\n") == displayed.rstrip(b"\r\n"),
                        "candidate differs from old experimental model-visible result")
        require([c["stage"] for c in actual["request_budget_checkpoints"]] ==
                ["before_task_publication","before_stdio_write"], "ordinary deadline checks changed")
        records[row["slot"]] = actual
    original_req = json.loads(b64decode(frozen["rows"][0]["frames"]["request_b64"]))
    sample = body(json.loads(b64decode(frozen["rows"][0]["frames"]["service_b64"])))
    controls = {}
    for label, req, engine, expect, calls, expired in make_controls(original_req,sample):
        result = execute(product,error_cls,encode(req),engine,expected_observes=calls,expired_at=expired)
        produced, = result["wire_packets"]
        response = body(produced)
        if expired:
            require(produced["result"]["isError"] and response["budget_stage"] == expired
                    and response["code"] == "live_request_expired", "expired old request changed semantics")
        rendered = (response or {}).get("facts",{}).get("surface_proximity",{}).get("value")
        if arm == "B" and expect is not None:
            require(rendered is not None and "distance_mm" in rendered
                    and canonical(rendered["distance_mm"]) == canonical(expect), "wrong targeted display: "+label)
        elif label != "preexisting_mm_not_changed":
            require(not rendered or "distance_mm" not in rendered, "ineligible reply changed: "+label)
        controls[label] = {"expected_mm_if_candidate": expect, **result}
    # Same in-memory engine object twice, original omitted-full call then explicit full.
    first = deepcopy(original_req)
    first["params"]["arguments"].pop("response_detail",None)
    second = deepcopy(first)
    second["id"] = "second"
    second["params"]["arguments"]["response_detail"] = "full"
    reuse = execute(product,error_cls,encode(first),sample,expected_observes=2,more=encode(second))
    a,b = [body(p) for p in reuse["wire_packets"]]
    require(canonical(a) == canonical(b) and len({c["same_return_object_id"] for c in reuse["engine_observe_calls"]}) == 1,
            "same cache return or omitted/explicit full changed")
    require("distance_mm" not in measurement(sample)
            and all(list(measurement(v).keys()).count("distance_mm") == int(arm=="B") for v in (a,b)),
            "engine cache gained output-only field or duplicate")
    scan = scan_controls(product,error_cls,frozen)
    tools = execute(product,error_cls,encode({"jsonrpc":"2.0","id":"catalog","method":"tools/list"}),
                    sample,expected_observes=0)["wire_packets"][0]
    require(len(tools["result"]["tools"]) == 6, "expected original six tool definitions")
    return save(raw_out, {"arm": arm, "live_install_source_verified": installation,
            "engine_return_boundary_only": True, "replays": records, "controls": controls, "reused_cache_object": reuse,
            "scan":scan,"catalog":tools})



def summarize(path_a,path_b,frozen_path):
    a,b = read(path_a),read(path_b)
    frozen = read(frozen_path)
    old_source = a["live_install_source_verified"]["identity"]["source_sha256"]
    new_source = b["live_install_source_verified"]["identity"]["source_sha256"]
    require(a["arm"] == "A" and b["arm"] == "B" and old_source == BASELINE and new_source != old_source,
            "both actual isolated product identities must differ exactly as specified")
    require(a["catalog"] == b["catalog"], "ordinary six-tool catalog changed")
    require(a["controls"].keys() == b["controls"].keys(), "different targeted tests")
    for label, left in a["controls"].items():
        right = b["controls"][label]
        raw_a, = left["wire_packets"]
        raw_b, = right["wire_packets"]
        expected = left["expected_mm_if_candidate"]
        if expected is not None:
            exact_only_mm(raw_a,raw_b,expected)
        else:
            require(left["wire_text"] == right["wire_text"], "negative/budget behavior changed: "+label)
        require(left["request_budget_checkpoints"] == right["request_budget_checkpoints"]
                and len(left["engine_observe_calls"]) == len(right["engine_observe_calls"]),
                "unrelated engine behavior changed: "+label)
    scan_a, scan_b = a["scan"], b["scan"]
    for aval,bval in zip(scan_a["thresholds"],scan_b["thresholds"],strict=True):
        require(aval["case"] == bval["case"] and aval["diagnostics"] == bval["diagnostics"], "scan work changed")
        for key, l in aval["modes"].items():
            r = bval["modes"][key]
            base = body(l["wire_packets"][0])
            new = body(r["wire_packets"][0])
            for value, source in ((base,old_source),(new,new_source)):
                identity = value["binding"].pop("runtime_source_sha256")
                require(identity == source, "real reducer did not bind scoped install")
            require(canonical(base) == canonical(new), "scan display changed: "+key)
    for key in ("synthetic_large_m","invalid_threshold_stock_error","unsupported_brief_falls_back_to_stock_full"):
        base, new = (body(doc[key]["wire_packets"][0]) for doc in (scan_a,scan_b))
        for value, source in ((base,old_source),(new,new_source)):
            if "binding" in value:
                require(value["binding"].pop("runtime_source_sha256") == source, "synthetic scan origin differs")
        require(canonical(base) == canonical(new), "scan boundary changed: "+key)
    observed = []
    for row in frozen["rows"]:
        slot = row["slot"]
        av,bv = a["replays"][slot],b["replays"][slot]
        require(av["input_bytes"] == bv["input_bytes"], "observed full request changed")
        require(len(av["engine_observe_calls"]) == len(bv["engine_observe_calls"]) == 1,
                "unexpected extra geometry request")
        exact_only_mm(av["wire_packets"][0],bv["wire_packets"][0],row["distance_mm"])
        observed.append({"slot":slot,"case_id":row["case_id"],"original_arm":row["arm"],
                         "source_distance_m":row["distance_m"],"candidate_distance_mm":row["distance_mm"],
                         "exact_distance_squared_m":row["exact_distance_squared_m"],
                         "same_case_original_candidate_display_bytes": row["arm"] == "B",
                         "default_ordinary_and_candidate_observe_count":[1,1],
                         "request_bytes_same":av["input_bytes"]==bv["input_bytes"],
                         "extra_display_bytes":bv["output_bytes"]-av["output_bytes"]})
    return {"status":"pass","source_identified_AB":{"A":old_source,"B":new_source},
            "ordinary_archive_replays_by_arm":{"A":len(a["replays"]),"B":len(b["replays"])},
            "direct_archived_005_visible_candidate_matches":sum(x["original_arm"]=="B" for x in observed),
            "rows":observed,"targeted_controls_by_arm":{x:len(a["controls"]) for x in "AB"},
            "scan_threshold_sources":[x["case"] for x in scan_a["thresholds"]],
            "scan_scope_counts":{"A":5,"B":5,"MCP_brief_full_omitted_arms_x_each":30},
            "original_counts_unchanged":True,"six_catalog_definitions_unchanged":True,
            "same_return_object_twice_unmodified":True,"outer_before_write_budget_unchanged":True,
            "baseline_archive_with_model_failure": frozen["archive_verdict_with_failed_answer"],
            "display_relay_only_controls_retain_prior_reference":{
                "proof":frozen["archive_offline_validation"],
                "not_part_of_product_observe_output": ["dual_consistent","structured_only",
                    "visible_representations_disagree","another_rpc_id","no_bound_request"],
                "reason":"ordinary output produces a single inner text record under the current codec; the server itself pairs transport IDs and has no upstream receipt or secondary projection to reconcile"},
            "engine_return_boundary_only":True,"new_geometry_reads":0,
            "Blender_started":0,"models_started":0,
            "inputs":{"freeze":pin(frozen_path),"source":pin(Path(__file__)),"A":pin(path_a),"B":pin(path_b)}}


def run(args):
    out = args.output.resolve()
    require(out.is_relative_to((ROOT/"audit").resolve()), "raw output outside private acceptance directory")
    out.mkdir(parents=True,exist_ok=False)
    paths = {}
    logs = {}
    status = {}
    for arm,pins in (("A",args.baseline),("B",args.candidate)):
        path = out/(arm+"_RESULT.json")
        launcher = Path(read(pins)["arm"]["command_prefix"][0])
        command = [str(launcher),"-I","-B","-X","utf8",str(Path(__file__).resolve()),
                   "worker","--arm",arm,"--pins",str(pins.resolve()),"--frozen",str(args.frozen.resolve()),
                   "--output",str(path)]
        began = now()
        result = subprocess.run(command,capture_output=True,check=False)
        wall = now()-began
        log = out/(arm+"_PROCESS.json")
        logs[arm] = save(log,{"command":command,"returncode":result.returncode,"closed_wall_ns":wall,
                               "stdout":result.stdout.decode("utf-8",errors="replace"),
                               "stderr":result.stderr.decode("utf-8",errors="replace")})
        status[arm] = result.returncode
        paths[arm] = path
    if any(status.values()):
        print(save(out/"RESULT.json",{"status":"fail","child_status":status,"runner_logs":logs,"no_Blender_or_model":True}))
        return 1
    summary = summarize(paths["A"],paths["B"],args.frozen)
    print(save(out/"RESULT.json",{**summary,"runner_logs":logs}))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("worker","run"))
    parser.add_argument("--arm",choices=("A","B"))
    parser.add_argument("--pins",type=Path)
    parser.add_argument("--baseline",type=Path,default=A_PINS)
    parser.add_argument("--candidate",type=Path,default=B_PINS)
    parser.add_argument("--frozen",type=Path,default=ROOT/"audit/FREEZE.json")
    parser.add_argument("--output",required=True,type=Path)
    opts=parser.parse_args()
    if opts.command=="worker":
        print(worker(opts.arm,opts.pins,opts.frozen,opts.output))
    else:
        raise SystemExit(run(opts))

