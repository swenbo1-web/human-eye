"""Reproduce actual old shape readings and check the ordinary 088 reply."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare088 import A_PRODUCT, BOOK, GALLERY, LOCKED, ROOT, ensure, host, pin, prior, put, read, stage
from check079 import invoke


def compared(rpc, leaf, tag, args):
    value = invoke(rpc, leaf, tag, args)
    ensure(value["status"] == "regional_reference_compared" and value["writes"] == 0 and
           not value["geometry_edit_authorized"] and not value.get("relation_ref"), value)
    return value


def originals(leaf, tag, value):
    mapped = []
    receipt = read(leaf / f"{tag}.json")
    for row in value.get("originals", []):
        frozen = pin(row["original_link"])
        ensure(frozen["sha256"] == row["sha256"] and row["size"] == [1440, 1440], row)
        if row["content_index"] is not None:
            unique = [part for part in receipt["images"] if part["content_index"] == row["content_index"]]
            ensure(len(unique) == 1 and unique[0]["sha256"] == frozen["sha256"] and
                   unique[0]["bytes"] == frozen["bytes"], row)
            mapped.append(frozen["sha256"])
    ensure(len(mapped) == receipt["image_count"], receipt["images"])
    return mapped


def check_same_measurements(value, previous):
    for role in ("target", "reference"):
        ensure(value[role] == previous[role], f"Old {role} measurements changed")
    for key in ("shape_evidence", "originals", "repair_direction", "feature_comparison", "image_bytes"):
        current = value[key]
        if key == "shape_evidence":
            current = {name: field for name, field in current.items() if name != "shape_intent"}
        ensure(current == previous[key], (key, current, previous[key]))


def forensic_full_profiles(rpc, leaf, book):
    full = book["baseline_wind"]["complete_independent_profiles_control"]
    reply = compared(rpc, leaf, "FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE", full["request"])
    for role, source in (("target", "current"), ("reference", "historical")):
        checks, section = full["source_checks"][source], reply[role]["section"]
        expected = checks["rows"]
        actual = section["trace_mm"]
        ensure(section["anchor_triangle"] == checks["anchor_face"] and
               section["covered"] == section["stations"] == len(expected) == 15 and
               all(x == row[0] and abs(height - row[1]) < .008 for (x, height), row in zip(actual, expected)), section)
        ensure(reply[role]["coverage"]["paired_same_material_location"] == 0, reply[role]["coverage"])
    ensure(reply["repair_direction"]["status"] == "unknown", reply["repair_direction"])
    originals(leaf, "FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE", reply)
    return reply


def wind(rpc, leaf, session, arm, owner, sources):
    book, frozen = read(BOOK), read(LOCKED)["wind"]
    outcomes = {}
    for name, old in frozen.items():
        label = "TRUE_087_" + name.upper()
        args = old["request"]
        ensure(args["session_id"] == session, session)
        answer = compared(rpc, leaf, label, args)
        check_same_measurements(answer, old["body"])
        ensure(originals(leaf, label, answer) == old["images"], name)
        ensure(("shape_intent" in answer["shape_evidence"]) == (arm == "B"), answer["shape_evidence"])
        if arm == "B":
            from candidate088 import check_intent
            check_intent(answer, book["baseline_wind"]["actual_087"][name]["sources"])
        record = read(leaf / (label + ".json"))
        outcomes[name] = {"ordinary": pin(leaf / (label + ".json")), "text_bytes": record["text_utf8_bytes"],
                          "wall_ns": record["wall_ns"], "originals": record["images"]}
    full = forensic_full_profiles(rpc, leaf, book)
    outcomes["complete_control"] = {"ordinary": pin(leaf / "FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE.json"),
                                    "feature_comparison": full["feature_comparison"]}
    if arm == "B":
        from candidate088 import check_intent, wind_boundary
        ensure(check_intent(full)["restoration"]["status"] == "unknown", full)
        outcomes["boundary"] = wind_boundary(rpc, leaf, owner, sources, frozen,
            book["baseline_wind"]["complete_independent_profiles_control"], compared)
    return outcomes


def cycle(generation, arm, case, product):
    started = perf_counter_ns()
    stage()
    exact = read(product)
    runtime, source = exact["product"]["identity"], Path(exact["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(exact["product"]["commit"]) == exact["product"], "Product identity changed")
    sources = read(GALLERY)["cases"][case]["sources"]
    original = sources["current"]["source"]
    leaf = ROOT / "engineering" / generation / (arm + "_" + case)
    leaf.mkdir(parents=True, exist_ok=False)
    receipt = {"status":"started", "arm":arm, "case":case, "current":original, "product":pin(product)}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]:"reference-shape-intent-" + case}
        owner = launcher.Owned(leaf / "native", original, launcher.prepare(),
                               {"cycle_id":ROOT.name, "status":"available", "token":generation})
        subject = sources["current"]["object_name"]
        host.base.gui_qa(owner, "SCENE_ADMISSION", f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode=='SCULPT' and bpy.context.view_layer.objects.active==obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""", leaf)
        config, session = prior.settings(leaf, runtime, owner, case, "B", source)
        effective = read(config)
        effective["local_refine"]["input_sha256"] = original["sha256"]
        guided = effective["local_refine"]["guided_reference"]
        if case == "artec":
            guided["continuation_actions"] = True
        guided["observation_to_trial"] = True
        guided["reviewed_draft_decision"] = True
        config = leaf / "ARMED_EFFECTIVE.json"
        put(config, effective)
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        receipt["host_ready_ns"] = perf_counter_ns() - started
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            put(leaf / "TOOLS.json", listing)
            compare_tool = next(tool for tool in listing if tool["name"] == prior.TOOL)
            ensure(len(listing) == 7 and "compare_reference" in compare_tool["inputSchema"]["properties"]["op"]["enum"],
                   "Original seven tool catalogue required")
            receipt["stdio_ready_ns"] = perf_counter_ns() - started
            if case == "wind":
                receipt["engineering"] = wind(rpc, leaf, session, arm, owner, sources)
            else:
                from candidate088 import artec
                receipt["engineering"] = artec(rpc, leaf, session, owner, subject, before, compared)
            after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            ensure(before == after and not list((leaf / "delivery").glob("*.blend")), "Read-only geometry or output changed")
        receipt["status"] = "passed"
    except Exception:
        receipt.update(status="failed", error=traceback.format_exc())
    finally:
        if owner is not None:
            receipt["closed"] = host.r1.closed_owner(owner)
        receipt["wall_ns"] = perf_counter_ns() - started
        receipt["source_unchanged"] = pin(original["path"]) == original
        put(leaf / "RESULT.json", receipt)
    print(leaf, receipt["status"], receipt["wall_ns"] / 1e9, flush=True)
    return receipt["status"] == "passed"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--arm", choices=("A", "B"), default="A")
    parser.add_argument("--case", choices=("wind", "artec"), default="wind")
    parser.add_argument("--product", type=Path, default=A_PRODUCT)
    opts = parser.parse_args()
    raise SystemExit(0 if cycle(opts.generation, opts.arm, opts.case, opts.product) else 1)
