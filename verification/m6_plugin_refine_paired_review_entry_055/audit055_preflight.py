"""Compare both actual App snapshots; retain differences by exact field path."""
from pathlib import Path

from freeze055 import ROOT, pin, read, write
from audit054_blind import frames, require
from audit054_wire import stable_native
from audit055_images import native_manifest
import audit_app054 as direct


LOCAL = "human_eye_local_refine"
CASES = ("numeric", "mixed", "same", "foreground", "unregistered", "editable")
DESCRIPTION_FIELDS = {
    (LOCAL, "description"),
    (LOCAL, "inputSchema", "properties", "reference_ref", "description"),
    (LOCAL, "inputSchema", "properties", "profile_detail", "description"),
}
REGISTERED_VALUE = (LOCAL, "inputSchema", "properties", "reference_ref", "const")


def differences(first, second, prefix=()):
    if type(first) is type(second) is dict and first.keys() == second.keys():
        return [row for key in sorted(first) for row in differences(first[key], second[key], prefix+(key,))]
    if type(first) is type(second) is list and len(first) == len(second):
        return [row for i, (a, b) in enumerate(zip(first, second, strict=True)) for row in differences(a, b, prefix+(i,))]
    return [{"path": prefix, "A": first, "B": second}] if first != second else []


def allowed_dynamic(path):
    if path in {("scope_ref",), ("next_requests", "measure", "scope_ref")}:
        return True
    if path in {("bilateral_change", "binding", "reference_ref"), ("opposite_eye_comparison", "binding", "reference_ref")}:
        return True
    if path[:1] in {("bilateral_change",), ("opposite_eye_comparison",), ("work",)} and path[-1] in {"wall_ns", "current_capture_wall_ns", "background_wall_ns", "pid"}:
        return True
    return len(path) >= 3 and path[0] == "images" and path[2:] in {("render_ns",), ("crop_ns",), ("native_full_render", "sha256")}


def actual_app(leaf):
    result = read(leaf / "RESULT.json")
    launch = read(leaf / "LAUNCH_BINDING.json")
    scope = stable_native(leaf, result)
    tx, _, answers = direct.pairs(leaf / "app_protocol")
    times = {mark["offset"]: mark for mark, _ in frames(leaf / "app_protocol")}
    catalog, = [row for _, row in tx if row.get("method") == "mcpServerStatus/list"]
    usable = answers[catalog["id"]][1]["result"]
    visible = {row["name"]: row["tools"] for row in usable["data"] if row["tools"]}
    require(set(visible) == {"human_eye"} and catalog["params"]["threadId"] == result["opened"]["thread_id"]
            and visible == read(direct.verified(result["opened"]["catalog"])), "catalog not bound to real clean App and thread")
    require(not any(row.get("method") in {"turn/start", "turn/steer"} for _, row in tx)
            and result["models_allowed"] == result["observed_turn_submissions"] == 0, "unexpected model submission in direct preflight")
    sources = [direct.audited_source(item.parent, launch["ordinary"]["identity"]["source_sha256"])
               for item in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    raw_catalogs = [row["catalog"] for row in sources if row["catalog"] is not None]
    require(raw_catalogs, "actual independent provider never advertised catalog")
    for offered in raw_catalogs:
        direct.compare_catalog(visible["human_eye"], offered)
    budget = read(leaf / "BUDGET.json")
    require(len(result["calls"]) == budget["admitted"] == budget["forwarded"] == budget["returned"], "lost scene request in direct preflight")
    observations = []
    for call in result["calls"]:
        reply = read(direct.verified(call))
        actual_bytes = direct.prove_call(reply, tx, answers, times, sources, result["opened"]["thread_id"], budget)
        body = read_body(reply["reply"])
        images = native_manifest(reply["reply"], {row["sha256"]: row for row in scope["private_render_artifacts"]}) if body.get("images") else []
        observations.append({"args": reply["arguments"], "envelope_error": reply["reply"]["isError"], "body": body,
                             "actual_app_wire": actual_bytes, "images": images})
    return {"actual_catalog": visible["human_eye"], "receipt": pin(leaf / "RESULT.json"), "calls": observations,
            "native_before_after": scope["unchanged_before"]["sha256"], "resources_closed": scope["owned_exit_receipts"]}


def read_body(reply):
    import json

    return json.loads(reply["content"][0]["text"])


def compare(root, dest):
    checks = {}
    for case in CASES:
        a, b = (actual_app(root / arm / case) for arm in ("A", "B"))
        require(a["native_before_after"] == b["native_before_after"], "actual native state differs between arms")
        catalog = differences(a["actual_catalog"], b["actual_catalog"])
        keys = {r["path"] for r in catalog}
        require(keys <= DESCRIPTION_FIELDS | {REGISTERED_VALUE}
                and (keys & DESCRIPTION_FIELDS == DESCRIPTION_FIELDS if case not in {"unregistered", "editable"} else not keys),
                "non-description catalog drift or missing qualified guide")
        outcomes = []
        for x, y in zip(a["calls"], b["calls"], strict=True):
            require(x["envelope_error"] == y["envelope_error"] and all(row["path"] == ("reference_ref",)
                        for row in differences(x["args"], y["args"])), "request semantics or error availability differs")
            delta = differences(x["body"], y["body"])
            require(all(allowed_dynamic(row["path"]) for row in delta), "actual same-argument reply changed materially")
            require([image["pixels"] for image in x["images"]] == [image["pixels"] for image in y["images"]], "paired image pixels differ")
            outcomes.append({"A_app": x["actual_app_wire"], "B_app": y["actual_app_wire"],
                             "allowed_dynamic_differences": delta, "same_pixels": bool(x["images"]),
                             "image_dimensions": [img["pixels"]["size"] for img in x["images"]], "is_error": x["envelope_error"]})
        checks[case] = {"A": a["receipt"], "B": b["receipt"], "catalog_differences": catalog, "readback": outcomes,
                        "both_native_unchanged_and_same": a["native_before_after"], "A_closed": a["resources_closed"], "B_closed": b["resources_closed"]}
    write(dest, {"status": "pass", "qualification": "actual zero-model App direct controls, no claim of model or end-user media receipt", "cases": checks})


if __name__ == "__main__":
    compare(ROOT / "preflight" / "app_001", ROOT / "audit" / "APP_EQUIVALENCE_001.json")
