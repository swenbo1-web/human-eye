"""Independent, read-only reconstruction using the locked photos and the two mesh records.
Run with python -B, no Blender, no imports of the candidate or evaluation code.
"""
import ast
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image

R = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
CANDIDATE = "47467a3e5fae2702d3c175e4c47f76ad36527012"
REVISION = "c9d1d1180259e2dec707d7f3e152b7b220f9f26b"
VIEWS = ("front", "oblique")
PNG = b"\x89PNG\r\n\x1a\n"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    return json.loads((R / p).read_bytes())


def pin(record):
    p = R / record["path"]
    assert sha(p.read_bytes()) == record["sha256"], p
    if "bytes" in record:
        assert p.stat().st_size == record["bytes"]
    return p


def disk_ns(p):
    return (R / p).stat().st_mtime_ns


def rgb(p):
    with Image.open(p) as im:
        return np.array(im.convert("RGB"))


def no_path(p):
    b = p.read_bytes()
    assert b.startswith(PNG)
    parts, i, removed = [PNG], 8, 0
    while i < len(b):
        j = i + int.from_bytes(b[i:i+4], "big") + 12
        if b[i+4:i+9] == b"tEXtF" and b[i+8:i+13] == b"File\0":
            removed += 1
        else:
            parts.append(b[i:j])
        i = j
    assert i == len(b)
    return b"".join(parts), removed


def patch_indices(vertices, old):
    # Odd crossings from a texel centre to the right.
    v = np.asarray(vertices)
    y, x = np.mgrid[v[:, 1].min():v[:, 1].max(), v[:, 0].min():v[:, 0].max()]
    inside = np.zeros_like(x, dtype=bool)
    for (ax, ay), (bx, by) in zip(v, np.roll(v, 1, axis=0)):
        if ay != by:
            inside ^= ((ay > y+.5) != (by > y+.5)) & (x+.5 < ax+(y+.5-ay)*(bx-ax)/(by-ay))
    return sorted(set(zip(y[inside], x[inside])) - set(old))


def recover(folder, spec, box):
    """Compute signed RGB corrections strictly before loading either private texture."""
    with np.load(folder / "NATIVE.npz", allow_pickle=False) as g:
        assert set(g.files) == {"points", "faces", "uv", "normals", "world", "materials",
                                "lighting", "texel_interpolation"}
        world = g["world"].astype(float)
        xyz = g["points"].astype(float) @ world[:3, :3].T + world[:3, 3]
        faces = g["faces"].reshape(-1, 3)
        with Image.open(folder / "TEXTURE.png") as im:
            size = im.size
        uv = g["uv"].astype(float).reshape(-1, 3, 2) * size
    rows = []
    for f in sorted(spec["writable_faces"]):
        t = uv[f]
        (x0, y0), (x1, y1) = np.floor(t.min(0)).astype(int), np.ceil(t.max(0)).astype(int)
        y, x = np.mgrid[y0:y1, x0:x1].reshape(2, -1)
        weights = np.column_stack([x+.5, y+.5, np.ones_like(x)]) @ np.linalg.inv(np.c_[t, np.ones(3)])
        mask = np.all(weights > 1e-7, axis=1)
        rows.extend(zip(x[mask], y[mask], weights[mask] @ xyz[faces[f]]))
    multiplicity = Counter((x, y) for x, y, _ in rows)
    rows = [(x,y,p) for x,y,p in rows if multiplicity[x,y] == 1]
    indices = np.array([(x, y) for x, y, _ in rows])
    positions = np.array([p for x, y, p in rows])
    diffs = []
    keep = np.ones(len(rows), dtype=bool)
    dy, dx = np.mgrid[-1:2, -1:2].reshape(2,-1)
    for v in VIEWS:
        c = spec["views"][v]
        world = np.array(c["world_camera"])
        pixels = (positions - world[:3, 3]) @ world[:3, :2] * [1440, -1440] / c["scale"] + 720
        x, y = np.floor(pixels).astype(int).T
        keep &= (x >= 1) & (x < 1439) & (y >= 1) & (y < 1439)
        if v == "front":
            keep &= (x >= box["x1"]) & (x < box["x2"]) & (y >= box["y1"]) & (y < box["y2"])
        sample = (y[:, None].clip(1, 1438)+dy, x[:, None].clip(1, 1438)+dx)
        old = rgb(folder / "archive" / (v+".png"))[sample].astype(np.int16)
        diffs.append(old-rgb(folder / (v+".png"))[sample])
    residual = np.hstack(diffs)[keep]
    low, high = residual.min(1), residual.max(1)
    corr = np.where(low >= 8, low//2, np.where(high <= -8, -((-high)//2), 0))
    nonzero = np.any(corr, axis=1)
    return np.column_stack([indices[keep], corr])[nonzero].astype("<i4"), int(keep.sum()), size


def receive(out, spec, folder, delta, count, height, clean_sha, deletion):
    e = (R / out["forecast"]).parent
    original = read(pin(dict(path=out["forecast"], sha256=out["sha256"])))["value"]
    def get(path):
        return read(e / path)
    def stream(path):
        return [json.loads(line) for line in (e / path).read_bytes().splitlines() if line]
    res = get("RESULT.json")
    proc = read(pin(res["product"]))["product"]
    hm = get("production/IDENTITY.json")["_meta"]["human_eye"]
    assert hm["source_sha256"] == proc["identity"]["source_sha256"]
    armed = get("ARMED.json")["local_refine"]
    a = armed["skin_appearance"]
    assert set(a["reference"]) == {"id","native","photos","registration","trusted_for_restoration","restoration_requested"}
    assert a["current_texture_sha256"] == sha((folder / "TEXTURE.png").read_bytes())
    assert a["writable_polygons"] == spec["writable_faces"]
    item = deletion[(e / "native/input.blend").relative_to(R).as_posix()]
    assert Path(item["recovery"]["path"]) == folder / "INPUT.blend"
    assert item["file"]["sha256"] == armed["input_sha256"] == spec["blend"]["sha256"] == get("native/CONFIG.json")["asset_sha256"]
    assert item["recovery"]["sha256"] == armed["input_sha256"]
    registered = get("INDEPENDENT_INPUTS.json")
    actual = {}
    for row in registered:
        src, dst = pin(row["source"]), pin(row["private_copy"])
        assert dst.parent == e / "registered" and row["source"]["sha256"] == row["private_copy"]["sha256"]
        actual[src.relative_to(folder).as_posix()] = dst.name
    assert len(registered) == len(actual) == 7
    assert set(actual) == {"NATIVE.npz","front.png","oblique.png","archive/NATIVE.npz",
                           "archive/front.png","archive/oblique.png","PAIR.json"}
    expected_gallery = {("history_" if "archive/" in p else "") + Path(p).stem:sha((folder/p).read_bytes())
                        for p in actual if p.endswith(".png")}
    assert {im["role"]:im["sha256"] for im in get("GALLERY.json")["value"]["images"]} == expected_gallery
    gui = stream("GUI_OPEN.jsonl")
    foreign = sorted({str(x["path"]) for x in gui if not Path(x["path"]).is_relative_to(e)})
    assert all(Path(p).name == "local_refine_visual.py" and Path(p).is_relative_to(R / "product_B" if proc["commit"] != CANDIDATE else R / "product_B2") for p in foreign), foreign
    assert "sys.addaudithook" in get("OPEN_OBSERVER.json")["request"]["params"]["code"]
    render = [read(p)["config"].get("registered_colour_surround") for p in e.rglob("RENDER_REQUEST.json")]
    render = [r for r in render if r]
    assert render and all(r["reference"] is None for r in render)
    for p in ("production/SPAWN.json", "production/TX.jsonl", "ARMED.json", "GUI_OPEN.jsonl", "native/CONFIG.json"):
        b = (e / p).read_bytes().lower()
        assert not any(token in b for token in (b"vault", b"healthy", b"full_reference", clean_sha.encode())), p
    tx, = [x for x in stream("production/TX.jsonl") if x.get("id") == 4]
    args = tx["params"]["arguments"]
    assert set(args) == {"op","box","reference_id","picture_ref","session_id","compare_surround_reference"}
    assert args["op"] == "assess_skin_appearance" and args["compare_surround_reference"]
    rx, = [x for x in stream("production/RX.jsonl") if x.get("id") == 4]
    assert json.loads(rx["result"]["content"][0]["text"]) == original
    px = original["photo_estimate"]
    assert px["samples_per_channel"] == 18 and px["minimum_signed_rgb8"] == 8
    assert count == px["unique_centres"] and px["unavailable_centres"] == 0
    assert px["consistent_centres"] == out["initial"] == len(delta)
    assert px["correction_sha256"] == sha(delta.tobytes())
    proposed = sorted(r["texel_top_left"] for r in original["footprint"]["proposed"])
    assert proposed == sorted(out["proposed"])
    assert set(map(tuple,proposed)) <= {(x,height-1-y) for x,y,*_ in delta}
    return dict(forecast=out["forecast"], commit=proc["commit"], source_sha256=hm["source_sha256"],
                approved=actual, gui_pid=res["owned_close"]["pid"], service_pid=get("production/SPAWN.json")["pid"],
                gui_python_open_count=len(gui), outside_this_workspace=foreign,
                render_requests_null_reference=len(render), rx_4_exact=True, prior_clean_texture_in_reference=False,
                locked_sha256=out["sha256"], proposed=len(proposed), mtime_ns=disk_ns(out["forecast"]))

def main():
    dev, test = read("B_LOCK.json"), read("TEST_LOCK.json")
    manifest = read("product_B2/PRODUCT.json")["product"]
    code = {}
    hashes = {e["path"]:e["sha256"] for e in manifest["identity"]["source_files"]}
    for name in ["appearance", "appearance_config", "colour_render", "photo_estimate"]:
        key = "human_eye_plugin/local_refine_"+name+".py"
        b = subprocess.check_output(["git","show",CANDIDATE+":"+key])
        assert sha(b) == hashes[key]
        code[name] = b.decode()
    assert 'photographic = ref is not None and "photos" in ref' in code["appearance"]
    branch, = [node for node in ast.walk(ast.parse(code["appearance"])) if isinstance(node,ast.If)
               and ast.unparse(node.test) == "photographic" and "estimate.infer(" in ast.unparse(node.body)]
    assert "archived_pixels(" not in ast.unparse(branch.body)
    assert "source.archived_pixels(ref['texture'])" in ast.unparse(branch.orelse)
    assert "archived_pixels(" not in code["photo_estimate"]
    for lock in (dev, test):
        assert lock["product"] == CANDIDATE
        for p, h in lock["sha256"].items():
            pin(dict(path=p, sha256=h))
    assert dev["rule"] == test["rule"]
    freeze = read("vault/FREEZE.json")
    auth = read("vault/RELEASE_AUTHORIZED.json")
    assert auth["both_development_outputs_locked"] and pin(auth["lock"]) == R/"B_LOCK.json"
    assert pin(auth["prior"]) == R/"vault/FREEZE.json"
    issued = read("vault/ISSUED.json")
    for p in issued["order"].values():
        pin(p)
    sealed = read(pin(freeze["frozen"]))
    recipe = read(pin(sealed["recipe"]))
    prior = read(pin(recipe["origin_source"]))
    rays = read(pin(freeze["rays"]))
    assert [r["source"] for r in rays] == sealed["sites"]
    error = []
    for p in rays:
        assert {x["view"] for x in p["rays"]} == set(VIEWS)
        for x in p["rays"]:
            assert x["first"] == "Registered surface" and x["face"] == p["source"]["face"]
            error.append(float(np.linalg.norm(np.array(x["hit"]) - p["source"]["point"])))
    assert max(error) < 1e-6
    cleanup = {x["file"]["relative"]:x for x in read("cleanup_105_receipts/PLAN_001.json")["actions"]}
    registry = {}
    for name in ("artec","lee","holdout"):
        key = "cases" if name == "artec" else "lee"
        release = read("source/HOLDOUT.json" if name == "holdout" else "source/PUBLIC_002.json")
        spec = release[key]["texture"]
        folder = pin(spec["blend"]).parent
        frame_box = release["box" if name == "artec" else "lee_box"]
        assert frame_box == prior["box" if name == "artec" else "lee_box"]
        assert spec["writable_faces"] == prior[key]["texture"]["writable_faces"]
        assert spec["protected_faces"] == prior[key]["texture"]["protected_faces"]
        delta, centres, size = recover(folder, spec, frame_box)
        with np.load(R/"estimates/v1public"/(name+".npz"), allow_pickle=False) as saved:
            assert np.array_equal(saved["interior"], delta), (name, delta.shape, saved["interior"].shape,
                                                              delta[:3], saved["interior"][:3])
        registry[name] = (key, folder, spec, delta, centres, size)
    truth = read(pin(freeze["score"]))
    assert read("vault/DEVELOPMENT_SCORE.json") == {key:truth[key] for key in ("artec","lee")}
    checks = {}
    masks = {}
    for name, (key, folder, spec, delta, centres, size) in registry.items():
        proof = read("vault/final_001/held_PROOF.json" if name == "holdout" else "vault/development_002/"+name+"_PROOF.json")
        assert {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} == {
            "INPUT.blend","TEXTURE.png","NATIVE.npz","front.png","oblique.png","GALLERY.json","STUDIO.json",
            "PAIR.json","archive/front.png","archive/oblique.png","archive/NATIVE.npz"}
        t = truth[name]
        current, clean = pin(t["current"]), pin(t["clean"])
        texture = (folder / "TEXTURE.png").read_bytes()
        assert texture == current.read_bytes() and current == pin(proof["current_texture"])
        blend = (folder/"INPUT.blend").read_bytes()
        assert blend.count(PNG) == 1 and texture in blend and clean.read_bytes() not in blend
        assert all(token not in blend for token in [b"healthy",b"HumanEye",b"vault"])
        del blend, texture
        damaged, healthy = rgb(current), rgb(clean)
        yx = sorted(map(tuple, np.argwhere(np.any(damaged != healthy, axis=2)).tolist()))
        with np.load(pin(t["indices"])) as ids:
            assert yx == sorted(map(tuple, ids["yx"].tolist()))
        masks[name] = yx
        if name == "holdout":
            assert pin(sealed["current"]) == current
            assert yx == patch_indices(recipe["polygon_xy"], masks["lee"])
            assert yx == sorted(tuple(x["yx"]) for x in sealed["sites"])
            a, b = np.array(yx).T
            assert np.array_equal(damaged[a,b], np.clip(healthy[a,b]+np.array(recipe["dn"]), *recipe["clamp"]))
        del damaged, healthy
        assert proof["old_context"] == proof["current_context"]
        assert proof["paths"] == ["//TEXTURE.png"] and proof["external"] == []
        assert proof["single_packed"] == [["FILE","//TEXTURE.png",True],["VIEWER","",False]]
        pair = read(folder / "PAIR.json")
        assert pair == proof["confirmed"]["views"] and all(pair["matching_context"].values())
        assert pair["input_sha256"] == spec["blend"]["sha256"]
        orig = prior[key]
        assert pin(spec["native"]).read_bytes() == pin(orig["texture"]["native"]).read_bytes()
        assert (folder/"archive/NATIVE.npz").read_bytes() == pin(orig["healthy"]["native"]).read_bytes()
        assert (folder/"archive/NATIVE.npz").read_bytes() == (folder/"NATIVE.npz").read_bytes()
        photos = {}
        for item in proof["png"]:
            source, target = pin(item["source"]), pin(item["published"])
            v = target.stem
            historical = target.parent == folder/"archive"
            assert v in VIEWS and (historical or target.parent == folder)
            if name == "holdout" and not historical:
                assert source == R/"vault/final_001"/("held_site_"+v+".png")
            else:
                assert source == pin(orig["healthy" if historical else "texture"]["views"][v]["file"])
            for field in ("scale","world_camera","full_resolution","crop"):
                assert spec["views"][v][field] == orig["texture"]["views"][v][field] == orig["healthy"]["views"][v][field]
            assert pair["views"][v]["history_sha256" if historical else "current_sha256"] == item["published"]["sha256"]
            stripped, removed = no_path(source)
            assert stripped == target.read_bytes() and removed == 1
            photos[target.relative_to(folder).as_posix()] = dict(origin=str(source), sha256=sha(stripped),
                                                                  only_removed="tEXt File")
        assert len(photos) == 4
        arms = {"final":test["outputs"][name]} if name == "holdout" else dev["outputs"][name]
        receipts = {k:receive(o,spec,folder,delta,centres,size[1],t["clean"]["sha256"],cleanup)
                    for k,o in arms.items()}
        assert receipts["final"]["commit"] == CANDIDATE
        scorefile = "fixture/RGB_"+name+"_001/RGB.json"
        score = read(scorefile)
        assert pin(score["origin"]["vault_receipt"]) == R/("vault/SCORE.json" if name == "holdout" else "vault/DEVELOPMENT_SCORE.json")
        checks[name] = dict(workspace=str(folder), png=photos, native_identical=True,
                            blend_packed_only_current=True, current_sha256=t["current"]["sha256"],
                            truth_sha256=t["clean"]["sha256"], changed_texels=len(yx),
                            unique_centres=centres, photo_only_corrections=len(delta), matched_raw_delta_sha256=sha(delta.tobytes()),
                            exact_production_receipts=receipts, oracle_score_mtime_ns=disk_ns(scorefile))
    assert len(set(masks["holdout"]) & set(masks["lee"])) == 0
    assert truth["holdout"]["clean"] == truth["lee"]["clean"]
    controls, clean_as_current = {}, []
    configs = sorted((R/"engineering").rglob("ARMED.json"))
    for p in configs:
        skin = read(p)["local_refine"]["skin_appearance"]
        ref = skin.get("reference") or {}
        if skin["current_texture_sha256"] in {v["clean"]["sha256"] for v in truth.values()}:
            clean_as_current.append(p.parent.parent.name)
        if "texture" not in ref:
            continue
        assert p.is_relative_to(R/"engineering/full_reference")
        key = "artec" if "artec" in str(p) else "lee"
        assert ref["texture"]["sha256"] == truth[key]["clean"]["sha256"]
        controls[key] = dict(registered=ref["texture"], config_ns=disk_ns(p),
                             pid=read(p.parent/"RESULT.json")["owned_close"]["pid"])
    assert len(controls) == 2 and sorted(clean_as_current) == ["b_healthy_001","b_light_001"]
    assert not {x["pid"] for x in controls.values()} & {a["gui_pid"] for c in checks.values() for a in c["exact_production_receipts"].values()}
    original = dict(read("fixture/SCORING_PRESET.json")["sources"])
    corrected = dict(read("fixture/SCORING_CORR_002.json")["sources"])
    archived = {n:sha(subprocess.check_output(["git","show",REVISION+":verification/m6_plugin_photo_colour_reference_105/fixture/"+n])) for n in corrected}
    assert all(archived[x] == corrected[x] for x in original)
    assert all(read("fixture/RGB_"+k+"_001/RGB.json")["scorer"]["sha256"] == archived["score105.py"] for k in registry)
    chronology = {
        "freeze":freeze["unix_ns"],"scoring_corr":disk_ns("fixture/SCORING_CORR_002.json"),
        "first_dev_forecasts":[checks[k]["exact_production_receipts"]["first"]["mtime_ns"] for k in ("artec","lee")],
        "final_dev_forecasts":[checks[k]["exact_production_receipts"]["final"]["mtime_ns"] for k in ("artec","lee")],
        "B_lock":dev["frozen_unix_ns"],"release_authorized":auth["unix_ns"],"holdout_published":issued["issued_unix_ns"],
        "holdout_photo_estimate":disk_ns("estimates/v1public/HOLDOUT.json"),
        "holdout_gallery":disk_ns(Path(test["outputs"]["holdout"]["forecast"]).parent / "GALLERY.json"),
        "issued_receipt_file":disk_ns("vault/ISSUED.json"),
        "holdout_forecast":checks["holdout"]["exact_production_receipts"]["final"]["mtime_ns"],
        "test_lock":test["frozen_unix_ns"],"scores":[c["oracle_score_mtime_ns"] for c in checks.values()]}
    assert chronology["holdout_published"] == disk_ns("source/HOLDOUT.json")
    series = [v if isinstance(v,list) else [v] for v in chronology.values()]
    assert all(max(a)<min(b) for a,b in zip(series,series[1:])), chronology
    first = read("vault/AFTER_LOCK.json")["first_failure"]
    for record in first["removed_paths"]:
        unsafe = pin(record["pin"])
        assert record["contained"].encode() in unsafe.read_bytes()
    failed = [str(p.relative_to(R)) for p in (R/"engineering").glob("a_*/texture/RESULT.json")
              if "development_001" in str(read(p)["asset"])]
    report = dict(delivery=REVISION, product=CANDIDATE, status="photo-only production evidence passes with scope limits",
        cases=checks, holdout=dict(same_lee_clean_base=True, changed_site_overlap=0, polygon_and_channel_delta_verified=True,
                                 sealed_sites=len(rays), witnesses=len(error), max_hit_world_error=max(error)),
        full_texture_controls_only=controls, timing_ns=chronology,
        engineering_armed_configs=len(configs), clean_as_current_controls=clean_as_current,
        candidate_branch=dict(photo_estimate_git_and_runtime_sources_matched=sorted(code),
                              photo_if_line=branch.lineno,full_texture_read_else_line=branch.orelse[0].lineno),
        first_sanitization_failure=dict(unsafe_png_records=len(first["removed_paths"]), affected_A=failed,
                                        unsafe_blend_filename_tail=first["stale_internal_filename_tail"]),
        scoring=dict(locked_preset_changed=[k for k in original if original[k]!=archived[k]],
                     corrected_scoring_manifest_not_in_lock=True,
                     scored_with_corr_002_sha256=archived["score105.py"],
                     other_final_sources_different_from_corr_002=[k for k in corrected if corrected[k]!=archived[k]]),
        limits=["Lee holdout is a distinct injected footprint on the same atlas and cameras, not an independent character.",
                "Oracle inputs existed before prediction. Timing is supported by linked records and local file mtimes, not a trusted external timestamp.",
                "Full atlas controls, data preparation and oracle scoring have the full clean texture. No such registration in the five photo forecasts.",
                "GUI audit covers Python open events under runs after hook installation, not all OS, native or subprocess reads.",
                "Independent reconstruction covers raw per-channel estimates. Final exclusions are compared against retained RPC proposals, not re-rendered."])
    Path(__file__).with_name("ISOLATION.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print({k:[v["photo_only_corrections"],v["exact_production_receipts"]["final"]["proposed"]] for k,v in checks.items()})
    print(report["scoring"])


if __name__ == "__main__":
    main()
