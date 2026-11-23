"""027 immutable archive acquisition adapter and all-pair reference binding.

Only archived transport and input validation are performed here.  No Blender
or geometric nearest-distance solver is started.  Adapter CPU is replay cost,
never a measurement of the historical Blender acquisition latency.
"""
from __future__ import annotations

import argparse
import copy
from decimal import Decimal, localcontext
from fractions import Fraction as Q
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private/inputs"
DEFAULT = PRIVATE / "INPUTS.json"
EVIDENCE = "6ab4e53409e539c71a377f48708f2f8725db6dde"
PRODUCT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
CONTRACT = "a699d28d57310105789d18c1af061a1adde30b09"
BATCH = "verification/m4_surface_scan_compact_facts_001/engineering/run_01"
QUAL = "verification/m4_surface_scan_001/qualification"
OLD_HOST_SHA = "9a63545aec488cead3be508f97afefc9fa7135beb82e85cff10ca7ad4d3b59e9"
FRAME_WIRE = {"BASE": "002", "REPEAT": "003", "EDIT": "007"}
THRESHOLD = .002


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def _verify_ref(ref):
    current = artifact(ref["path"])
    if any(current[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("frozen_archive_changed:" + ref["path"])


def _git(commit, path):
    raw = subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT)
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    expected = subprocess.check_output(["git", "rev-parse", commit + ":" + path], cwd=ROOT, text=True).strip()
    if blob != expected:
        raise ValueError("Git_object_identity_failed:" + path)
    return raw, blob


def _fresh(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("refuse_to_replace_frozen_archive:" + str(path))
    else:
        with path.open("xb") as stream:
            stream.write(raw)


def _save(path, value):
    _fresh(path, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n")
    return artifact(path)


def _decode_wire(raw):
    outer = json.loads(raw)
    if outer.get("status") != "success" or outer.get("result", {}).get("executed") is not True:
        raise ValueError("archived_outer_capture_not_success")
    text = outer["result"]["result"]
    prefix = "HUMAN_EYE_BLENDER_MCP:"
    if not isinstance(text, str) or not text.startswith(prefix) or not text.endswith("\n") or "\n" in text[:-1]:
        raise ValueError("archived_fixed_capture_envelope_invalid")
    envelope = json.loads(text[len(prefix):-1])
    if envelope.get("protocol_version") != "1.0" or "error" in envelope:
        raise ValueError("archived_capture_protocol_invalid")
    packet = envelope["result"]
    if packet.get("schema") != "human-eye-scene-delta-v1":
        raise ValueError("archived_resource_delta_required")
    return packet


def _expand_for_binding(packet, resources):
    """Independent transport-only array binding; runtime uses product decoder."""
    for resource in packet["resources"]:
        resources[resource["id"]] = resource
    live = set(packet["live_resources"])
    for key in list(resources):
        if key not in live:
            del resources[key]
    result = copy.deepcopy(packet["capture"])
    for mesh in result["capture"]["meshes"]:
        link = mesh.pop("_scene_resource")
        resource = resources[link["id"]]
        if resource["revision"] != link["revision"]:
            raise ValueError("archived_resource_revision_missing")
        matrix = link["matrix"]
        mesh["vertices"] = [[(sum(matrix[k][a]*p[a] for a in range(3))+matrix[k][3])*link["scale"]
                             for k in range(3)] for p in resource["vertices_local"]]
        mesh["faces"] = resource["faces"]
    return result


def _truth(doc):
    if not doc["passed"] or len(doc["pairs"]) != 276:
        raise ValueError("independent_276_pair_truth_required")
    pairs = {}
    threshold_sq = Q.from_float(THRESHOLD)**2
    for row in doc["pairs"]:
        key = tuple(sorted((row["object_a"], row["object_b"])))
        if key in pairs:
            raise ValueError("duplicate_independent_truth_pair")
        squared = Q(int(row["exact_squared_distance_m2"]["numerator"]), int(row["exact_squared_distance_m2"]["denominator"]))
        if (squared <= threshold_sq) is not row["matches_threshold"]:
            raise ValueError("independent_binary64_threshold_membership_differs")
        pairs[key] = row
    return pairs


def prepare(output_dir=None):
    began, cpu = time.perf_counter(), time.process_time()
    out = Path(output_dir).resolve() if output_dir else PRIVATE
    if not out.is_relative_to((HERE / "private").resolve()):
        raise ValueError("input_outputs_must_stay_in_027_private")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "INPUTS.json").exists():
        return load(out / "INPUTS.json")
    originals = {}

    def get(label, relative, commit=EVIDENCE):
        raw, blob = _git(commit, relative)
        path = out / (label + (".bin" if relative.endswith(".bin") else ".json" if relative.endswith(".json") else ".txt"))
        _fresh(path, raw)
        originals[label] = dict(artifact(path), source_git=commit, source_path=relative, git_blob_sha1=blob)
        return json.loads(raw) if relative.endswith(".json") else raw

    get("CONTRACT", "docs/M6_BOUNDED_SURFACE_SCAN_027_TASK.md", CONTRACT)
    host_raw = get("PRODUCT_blender_host", "human_eye_plugin/blender_host.py", PRODUCT)
    new_host_sha = hashlib.sha256(host_raw).hexdigest()
    frames, resource_state = {}, {}
    for frame, wire in FRAME_WIRE.items():
        raw = get(frame + "_WIRE_RESPONSE", BATCH + "/native/WIRE/" + wire + "/RESPONSE.bin")
        get(frame + "_WIRE_REQUEST", BATCH + "/native/WIRE/" + wire + "/REQUEST.bin")
        packet = _decode_wire(raw)
        acquisition = _expand_for_binding(packet, resource_state)
        state = "edit" if frame == "EDIT" else "base"
        snapshot = get(frame + "_ACTUAL_SNAPSHOT", BATCH + "/" + state + "_ACTUAL_SNAPSHOT.json")
        qualification_snapshot = get(frame + "_QUALIFIED_SNAPSHOT", QUAL + "/" + state.upper() + "_SNAPSHOT.json")
        source_binding = get(frame + "_SOURCE_BINDING", BATCH + "/" + state + "_SOURCE_BINDING.json")
        source_a = {k:v for k,v in snapshot.items() if k not in ("pid", "blend_filepath")}
        source_b = {k:v for k,v in qualification_snapshot.items() if k not in ("pid", "blend_filepath")}
        if canonical(source_a) != canonical(source_b) or not source_binding["passed"] or hashlib.sha256(canonical(source_a)).hexdigest() != source_binding["geometry_and_source_sha256"]:
            raise ValueError("actual_native_snapshot_qualification_mismatch:" + frame)
        expected = {o["name"]:o for o in snapshot["objects"]}
        names = {}
        for mesh in acquisition["capture"]["meshes"]:
            native = expected[mesh["name"]]
            if canonical(mesh["vertices"]) != canonical(native["vertices_world"]) or mesh["faces"] != native["triangles"]:
                raise ValueError("actual_wire_snapshot_native_arrays_differ:" + frame + ":" + mesh["name"])
            names[mesh["object_id"]] = mesh["name"]
        if len(names) != 24 or len(acquisition["coverage"]) != 24 or len(acquisition["pairs"]) != 276:
            raise ValueError("actual_full_scan_coverage_not_24_276")
        if acquisition["binding"]["host_source_sha256"] != OLD_HOST_SHA:
            raise ValueError("old_host_source_identity_changed")
        truth = get(frame + "_TRUTH", QUAL + "/" + state.upper() + "_TRUTH.json")
        pairs = _truth(truth)
        declared = set(itertools.combinations(sorted(names.values()), 2))
        if set(pairs) != declared:
            raise ValueError("independent_complete_pair_domain_mismatch")
        dispositions, retained = {}, 0
        for row in acquisition["pairs"]:
            key = tuple(sorted(names[oid] for oid in row["object_ids"]))
            if key in dispositions or key not in pairs:
                raise ValueError("duplicate_archived_acquisition_pair")
            dispositions[key] = row["disposition"]
            if row["disposition"] == "retained":
                retained += 1
            elif row["disposition"] == "excluded_strict_bound":
                exact = pairs[key]["exact_squared_distance_m2"]
                if not row["lower_bound_m"] > THRESHOLD or Q.from_float(row["lower_bound_m"])**2 > Q(int(exact["numerator"]),int(exact["denominator"])):
                    raise ValueError("archived_prefilter_not_independently_conservative")
            else:
                raise ValueError("unexpected_archived_unknown_source")
        expected_counts = (114,72) if frame == "EDIT" else (112,71)
        if (retained, sum(p["matches_threshold"] for p in pairs.values())) != expected_counts:
            raise ValueError("frozen_scan_denominators_changed")
        full = get(frame + "_HISTORICAL_FULL", BATCH + "/" + state + "_full_RESPONSE_RECEIPT.json")
        for detail, label in (("brief", state + "_brief_REQUEST.json" if state == "base" else "edit_default_REQUEST.json"), ("full", state + "_full_REQUEST.json")):
            get(frame + "_REQUEST_" + detail.upper(), BATCH + "/" + label)
        # EDIT's old default is the ordinary brief/default declaration.  Only
        # response_detail is explicitly normalized by request() when requested.
        frames[frame] = {"state": state.upper(), "wire_response": originals[frame + "_WIRE_RESPONSE"],
            "actual_snapshot": originals[frame + "_ACTUAL_SNAPSHOT"], "truth": originals[frame + "_TRUTH"],
            "historical_full": originals[frame + "_HISTORICAL_FULL"],
            "requests": {d: originals[frame + "_REQUEST_" + d.upper()] for d in ("brief", "full")},
            "retained_pairs": retained, "matches": expected_counts[1], "objects": names,
            "resource_updates": len(packet["resources"]), "capture_state": acquisition["capture"]["capture_state"],
            "source_arrays_equal_actual_native": True, "all_276_prefilter_dispositions_bound": True,
            "historical_public_match_order": [[o["name"] for o in r["objects"]] for r in full["body"]["matches"]]}
    base = json.loads(Path(frames["BASE"]["actual_snapshot"]["path"]).read_bytes())
    edit = json.loads(Path(frames["EDIT"]["actual_snapshot"]["path"]).read_bytes())
    changed = [a["name"] for a,b in zip(base["objects"],edit["objects"]) if canonical(a)!=canonical(b)]
    if changed != ["Obj_008"]:
        raise ValueError("fixed_only_Obj008_edit_changed")
    doc = {"schema": "m6-bounded-surface-scan-archive-v1", "cycle_id": "M6-BOUNDED-SURFACE-SCAN-027",
        "files": originals, "input_source": artifact(__file__), "frames": frames,
        "default_sequence": ["BASE","REPEAT","EDIT"], "product_git": PRODUCT, "evidence_git": EVIDENCE,
        "host_adaptation": {"field": "capture.binding.host_source_sha256", "original": OLD_HOST_SHA,
                            "current": new_host_sha, "scope": "explicit_archive_compatibility_binding_only_no_claim_of_current_host_execution"},
        "changed_objects": changed, "threshold_binary64": THRESHOLD, "threshold_exact": str(Q.from_float(THRESHOLD)),
        "work": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu},
        "Blender": 0, "MCP_calls": 0, "distance_solver_calls": 0,
        "gate": "original_requests_native_sources_and_all276_independent_truth_bound"}
    _save(out / "INPUTS.json", doc)
    return doc


def load(archive_path=None, *, verify_files=True):
    path = Path(archive_path or DEFAULT)
    if path.is_dir():
        path /= "INPUTS.json"
    doc = json.loads(path.read_bytes())
    if verify_files:
        _verify_ref(doc["input_source"])
        for ref in doc["files"].values():
            _verify_ref(ref)
    return doc


def request(frame, detail="brief", archive_path=None):
    doc = load(archive_path)
    original = json.loads(Path(doc["frames"][frame]["requests"][detail]["path"]).read_bytes())
    original["id"] = "027_" + frame + "_" + detail
    original["params"]["arguments"]["response_detail"] = detail
    return original


class ReplayTransport:
    def __init__(self, host, archive_path=None, sequence=("BASE","REPEAT","EDIT"), manifest_sha256=None):
        started = time.perf_counter_ns()
        path = Path(archive_path or DEFAULT)
        if path.is_dir():
            path /= "INPUTS.json"
        raw = path.read_bytes()
        read_end = time.perf_counter_ns()
        checksum = hashlib.sha256(raw).hexdigest()
        hashed = time.perf_counter_ns()
        if manifest_sha256 is not None and checksum != manifest_sha256:
            raise ValueError("driver_pinned_archive_manifest_changed")
        self.host, self.manifest = host, json.loads(raw)
        decoded = time.perf_counter_ns()
        self.sequence = tuple(sequence)
        if not self.sequence or any(f not in self.manifest["frames"] for f in self.sequence):
            raise ValueError("finite_archived_frame_schedule_required")
        if host._readonly_host_source_sha256 != self.manifest["host_adaptation"]["current"]:
            raise ValueError("adapter_requires_fixed_ba79_current_host_source")
        self.original_request = host._request
        self.records, self.index = [], 0
        self.installed_request = self._request
        host._request = self.installed_request
        self.installation = dict(manifest_path=str(path.resolve()),manifest_bytes=len(raw),manifest_sha256=checksum,
            expected_manifest_sha256=manifest_sha256,manifest_read_ns=read_end-started,
            manifest_hash_ns=hashed-read_end,manifest_json_decode_ns=decoded-hashed,
            validate_and_install_ns=time.perf_counter_ns()-decoded,
            full_archive_verification="parent_outside_timed_worker; per-frame original wire SHA checked in request")

    def _request(self, command, payload):
        started, cpu = time.perf_counter_ns(), time.process_time()
        if command != "capture_surface_scan" or self.index >= len(self.sequence):
            raise ValueError("archive_replay_only_allows_frozen_surface_scan_schedule")
        if payload.get("threshold_m") != THRESHOLD or time.perf_counter_ns() >= payload["deadline_ns"]:
            raise ValueError("archive_replay_threshold_or_original_deadline")
        frame = self.sequence[self.index]
        record = {"frame": frame, "index": self.index, "command": command, "kind": "archived_wire_replay_not_live_capture"}
        self.index += 1
        try:
            ref = self.manifest["frames"][frame]["wire_response"]
            read_started = time.perf_counter_ns()
            raw = Path(ref["path"]).read_bytes()
            read_end = time.perf_counter_ns()
            if len(raw) != ref["bytes"] or hashlib.sha256(raw).hexdigest() != ref["sha256"]:
                raise ValueError("per_frame_original_wire_identity_changed")
            identity_checked = time.perf_counter_ns()
            packet = _decode_wire(raw)
            decoded = time.perf_counter_ns()
            binding = packet["capture"]["binding"]
            if binding["host_source_sha256"] != OLD_HOST_SHA:
                raise ValueError("archived_host_adaptation_anchor_changed")
            binding["host_source_sha256"] = self.host._readonly_host_source_sha256
            adapted = time.perf_counter_ns()
            if len(canonical(packet)) > payload["max_response_bytes"]:
                raise ValueError("archive_replay_response_budget")
            value = self.host._scene_decoder.apply(packet)
            finished = time.perf_counter_ns()
            if finished >= payload["deadline_ns"]:
                raise ValueError("archive_replay_original_deadline_after_decode")
            record.update(status="complete", wire=ref, request_validation_ns=read_started-started,read_ns=read_end-read_started,
                raw_identity_hash_ns=identity_checked-read_end,json_decode_ns=decoded-identity_checked,
                host_identity_adapt_ns=adapted-decoded,
                product_decoder_and_budget_ns=finished-adapted, total_ns=finished-started,
                CPU_s=time.process_time()-cpu, archived_resource_updates=len(packet["resources"]),
                decoder_stats=self.host._scene_decoder.work_totals(),
                original_host_sha256=OLD_HOST_SHA, adapted_host_sha256=self.host._readonly_host_source_sha256)
            return value
        except Exception as error:
            record.update(status="failed", error=repr(error), total_ns=time.perf_counter_ns()-started, CPU_s=time.process_time()-cpu)
            raise
        finally:
            self.records.append(record)

    def restore(self):
        if self.host._request is not self.installed_request:
            raise ValueError("archive_adapter_request_replaced_by_another_owner")
        self.host._request = self.original_request
        return {"restored": True, "frames_consumed": self.index, "records": self.records,"installation":self.installation}


def install(host, archive_path=None, sequence=("BASE","REPEAT","EDIT"), manifest_sha256=None):
    return ReplayTransport(host, archive_path, sequence, manifest_sha256)


def recover_matches(result):
    if "display_encoding" not in result:
        return result["matches"]
    if result["display_encoding"] != "surface-scan-task-table-v1":
        raise ValueError("unknown_public_scan_table_encoding")
    common = result.get("match_metadata", {})
    exceptions = {r["match_index"]:r["metadata"] for r in result.get("match_exceptions", [])}
    restored = []
    for i, row in enumerate(result["matches"]):
        na, nb, a, b, distance, mm = row
        objects = [result["objects"][a],result["objects"][b]]
        if [o["name"] for o in objects] != [na,nb] or struct.pack(">d",float(mm)) != struct.pack(">d",distance*1000):
            raise ValueError("public_table_object_or_distance_mapping_invalid")
        restored.append({**common,**exceptions.get(i,{}),"objects":objects,"distance_m":distance})
    return restored


def _sqrt(value):
    if value == 0:
        return 0.0
    with localcontext() as context:
        context.prec = 200
        x = float((Decimal(value.numerator)/Decimal(value.denominator)).sqrt())
    for p in (x,math.nextafter(x,0.0),math.nextafter(x,math.inf)):
        lo = (Q.from_float(math.nextafter(p,0.0))+Q.from_float(p))/2
        hi = (Q.from_float(p)+Q.from_float(math.nextafter(p,math.inf)))/2
        even = struct.unpack(">Q",struct.pack(">d",p))[0]%2 == 0
        if (lo*lo<value or even and lo*lo==value) and (value<hi*hi or even and value==hi*hi):
            return p
    raise ValueError("independent_exact_sqrt_rounding_not_established")


def verify(archive_path, frame, body, work, detail="brief"):
    """Check all 276 truth dispositions and public identities/order/distance bits.

    Exact geometric membership of public points is the independent runner's
    witness check; full historical point bit equality is mandatory here.
    """
    doc = load(archive_path)
    spec = doc["frames"][frame]
    truth = _truth(json.loads(Path(spec["truth"]["path"]).read_bytes()))
    names = spec["objects"]
    if (body["result_kind"] != "surface_scan" or body["status"] != "complete" or body["threshold_m"] != THRESHOLD
            or body["scope_issues"] or body["unsupported_objects"] or body["unresolved"]
            or not body["delivery"]["complete"] or body["coverage"]["total_pairs"] != 276):
        raise AssertionError("complete_original_scan_scope_not_preserved")
    dispositions = work["dispositions"]
    if len(dispositions) != 276:
        raise AssertionError("all276_diagnostic_dispositions_required")
    seen = set()
    counts = {k:0 for k in ("bound_excluded","measured_match","measured_nonmatch","unknown","deferred")}
    negative = 0
    for row in dispositions:
        pair = tuple(sorted(names[oid] for oid in row["object_ids"]))
        state = row["status"]
        if pair in seen or pair not in truth or state not in counts:
            raise AssertionError("duplicate_or_unknown_scan_disposition")
        seen.add(pair);counts[state]+=1
        expected = truth[pair]
        if (state == "measured_match") is not expected["matches_threshold"] or state in ("unknown","deferred"):
            raise AssertionError("false_match_nonmatch_or_new_unknown")
        exact = expected["exact_squared_distance_m2"]
        squared = Q(int(exact["numerator"]),int(exact["denominator"]))
        if state == "bound_excluded":
            if row["lower_bound_m"] <= THRESHOLD or Q.from_float(row["lower_bound_m"])**2 > squared:
                raise AssertionError("nonconservative_prefilter_disposition")
        elif "distance_m" in row:
            if struct.pack(">d",row["distance_m"]) != struct.pack(">d",_sqrt(squared)):
                raise AssertionError("measured_distance_binary64_not_independent_exact_rounding")
        elif state == "measured_nonmatch" and row.get("negative_certificate") is True:
            negative += 1
        else:
            raise AssertionError("missing_real_distance_without_declared_negative_certificate")
    actual = recover_matches(body)
    if [[o["name"] for o in r["objects"]] for r in actual] != spec["historical_public_match_order"]:
        raise AssertionError("original_public_match_identity_or_order_changed")
    old = json.loads(Path(spec["historical_full"]["path"]).read_bytes())["body"]["matches"]
    point_equal = 0
    for row, prior in zip(actual,old):
        pair = tuple(sorted(o["name"] for o in row["objects"]))
        if not truth[pair]["matches_threshold"] or any(names[o["id"]] != o["name"] for o in row["objects"]):
            raise AssertionError("public_match_native_identity_wrong")
        if struct.pack(">d",row["distance_m"]) != struct.pack(">d",prior["distance_m"]):
            raise AssertionError("original_public_distance_bits_changed")
        if detail == "full":
            for key in ("point_a_world","point_b_world"):
                if (key in row) != (key in prior):
                    raise AssertionError("original_public_point_presence_changed")
                if key not in row:
                    continue
                a,b = row[key],prior[key]
                if a is None or b is None:
                    if a is not b:
                        raise AssertionError("original_public_point_None_semantics_changed")
                elif (type(a) is not list or type(b) is not list or len(a)!=3 or len(b)!=3
                      or any(struct.pack(">d",x)!=struct.pack(">d",y) for x,y in zip(a,b))):
                    raise AssertionError("original_public_point_coordinate_bits_changed")
            point_equal += 1
    if len(actual) != spec["matches"] or any(body["coverage"].get(k) != n for k,n in counts.items()):
        raise AssertionError("public_coverage_denominator_or_partition_changed")
    return {"status":"pass","frame":frame,"all_pair_dispositions":276,"matches":len(actual),"counts":counts,
            "declared_private_negative_dispositions":negative,"public_order_and_distance_bits_equal_historical":True,
            "historical_full_point_pairs_bit_equal":point_equal if detail=="full" else None,
            "independent_point_membership_check":"separate_runner_responsibility"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    doc = load() if args.verify else prepare()
    print(json.dumps({"manifest":artifact(DEFAULT),"gate":doc["gate"],"work":doc["work"]}))
