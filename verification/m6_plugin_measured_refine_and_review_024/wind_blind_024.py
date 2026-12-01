"""Create one blind native-pixel Wind viewing packet from a verified local file."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import secrets
import traceback

from PIL import Image, ImageDraw

import wind024 as wind


ROOT = wind.ROOT
PRODUCT_SOURCE = ROOT / "candidate/src"
PLAN = ROOT / "wind_assets_001/PLAN.json"
FORMAL = ROOT / "runtime/formal_001"
TECHNICAL = ROOT / "wind_engineering_001/RESULT.json"
TECHNICAL_REL = "wind_engineering_001/VERIFICATION_FIRST.json"
OUTPUT_NAMES = {"front": "02_detail_front.png", "target_angle": "03_detail_oblique.png",
                "portrait": "01_full_face.png"}
LABELS = ("0  Original", "1", "2")


def caution(delivery):
    readback = delivery["verification"]["readback"]
    required = readback["checks"]
    wind.need(delivery["status"] == "verified" and delivery["verified"] and required and all(required.values()),
              "The selected delivery must pass the exact independent reopen")
    return readback


def sources(mode):
    wind_status = wind.read(FORMAL / "wind_STATUS.json")
    native_path = FORMAL / "wind/ACTUAL_DELIVERY.json"
    actual = wind.read(native_path) if native_path.exists() else {}
    if mode == "selected":
        wind.need(actual.get("status") == "verified" and wind_status["observed_turn_submissions"] == 1,
                  "A genuine model-selected, independently verified file is required")
        ready = caution(actual["reopen"])
        saved = actual["reopen"]["save_receipt"]
        artifact = actual["file"]
        source = wind.pin(native_path)
        meaning = "actual_model_selected"
    else:
        wind.need(actual.get("status") != "verified", "Use the verified model-selected artifact when it exists")
        engineering = wind.read(TECHNICAL)
        wind.need(engineering["status"] == "pass" and engineering["model_selection"] is False,
                  "The optional engineering comparison must independently qualify")
        proof = wind.read(ROOT / TECHNICAL_REL)["body"]
        ready = caution(proof)
        saved, artifact, source = proof["save_receipt"], engineering["delivery"], wind.pin(TECHNICAL)
        meaning = "engineering_control_only"
    wind.route.repair.checked(artifact)
    wind.need(saved["saved_sha256"] == artifact["sha256"] and
              saved["evaluated_geometry_sha256"] == ready["evaluated_geometry_sha256"] and
              saved["shape_key_coordinate_sha256"] == ready["shape_key_coordinate_sha256"],
              "Saved file, selected draft and independent native coordinates disagree")
    return meaning, source, artifact, ready, wind.pin(FORMAL / "wind_STATUS.json")


def neutral_boards(out, plan, rows, candidate, why, source, original_cost):
    prior = plan["previous_geometry"]
    old_draft = plan["old_draft"]
    items = ((old_draft, "existing", prior["evaluated_geometry_sha256"]),
             (candidate, "comparison", rows["evaluated_geometry_sha256"]))
    randomized = sorted(items,key=lambda tup: sha256(("wind-blind-m6-024\x00"+tup[0]["sha256"]).encode("ascii")).digest())
    before = plan["past_images"]
    after = {photo["role"]:photo for photo in rows["images"]}
    receipt = {}
    for view in wind.ORDER:
        original, old, new = (before[view+"_before"],before[view+"_preview"],after[view+"_preview"])
        reopened_original = after[view+"_before"]
        wind.need(original["camera"] == old["camera"] == new["camera"] == reopened_original["camera"],
                  "Camera drift in blind comparison")
        paths = {"existing":wind.route.repair.checked(old["image"]),
                 "comparison":wind.route.repair.checked(new["file"])}
        with Image.open(wind.route.repair.checked(original["image"])) as src:
            base=src.convert("RGB")
        with Image.open(wind.route.repair.checked(reopened_original["file"])) as src:
            wind.need(src.convert("RGB").tobytes()==base.tobytes(),"Current original pixels do not match locked original")
        images=[base]
        for _,state,_ in randomized:
            with Image.open(paths[state]) as im:
                images.append(im.convert("RGB"))
        width, height = base.size
        wind.need(all(im.size == (width,height) for im in images),"Blind panel dimensions differ")
        spacer,border = 24,40
        composed = Image.new("RGB",(3*width+2*spacer,height+border),"#eeeeee")
        labels = ImageDraw.Draw(composed)
        for index, image in enumerate(images):
            x=index*(width+spacer)
            composed.paste(image,(x,border))
            labels.text((x+12,12),LABELS[index],fill="#161616")
        output = out/OUTPUT_NAMES[view]
        with output.open("xb") as stream:
            composed.save(stream,format="PNG")
        receipt[view]={"board":wind.pin(output),"native_panel_size":[width,height],
            "exact_panel_rgb_sha256":[sha256(im.tobytes()).hexdigest() for im in images],
            "camera":original["camera"]}
    mapping=[]
    for i,(ref,state,geom) in enumerate(randomized,1):
        copy=wind.route.own_copy(ref,out/f"draft_{i:02}.blend")
        mapping.append({"panel":i,"source_file":ref,"anonymous_copy":copy,"kind":state,"evaluated_geometry_sha256":geom})
    wind.write(out/"PRIVATE_BIRTHS.json",{"status":why,"selected_source_receipt":source,"panel_mapping":mapping,
        "frozen_registration":plan["registration"],"frozen_visual":plan["visual"],
        "immutable_original":plan["asset"],"actual_reopened_images":receipt,"render_gate":original_cost})
    return {role:pic["board"] for role,pic in receipt.items()}


def render(out, mode):
    why, source, artifact, proof, prior_case = sources(mode)
    out.mkdir(exist_ok=False)
    started=wind.route.now()
    root=out/"render_work"
    root.mkdir()
    plan=wind.read_plan(PLAN)
    prev=plan["previous_geometry"]
    wind.need(proof["base_geometry_sha256_from_zero_weight"]==prev["base_geometry_sha256"]
        and proof["evaluated_geometry_sha256"] != prev["evaluated_geometry_sha256"]
        and proof["shape_key_coordinate_sha256"] != prev["shape_key_coordinate_sha256"],
        "An old draft or changed basis cannot be used as a new candidate")
    product = wind.route.product()
    guide = wind.read(wind.route.repair.checked(plan["registration"]))
    row = {**plan,"asset":artifact,"before":plan["asset"]}
    gui = wind.route.BASE.load_owner()
    gui.ASSET_SHAS = {artifact["sha256"]:"wind-final"}
    support = gui.prepare()
    owner = None
    reached = {"status":"error","kind":why,"formal_cell":prior_case,"start_ns":started}
    try:
        owner=gui.Owned(root/"native",artifact,support,{"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        wind.route.repair.prepare_owner(owner,root,guide["object_name"])
        config = wind.route.make_config(root,owner,row,product,support)
        with wind.route.repair.r1.client(root/"ordinary",config,product["identity"]) as rpc:
            views,_=wind.receipt(rpc,root,"REOPEN_VIEW","view_preview",preview_ref="current",view_set="complete")
        wind.need(views["status"]=="preview_view" and len(views["images"])==6
                  and views["base_geometry_sha256"]==proof["base_geometry_sha256_from_zero_weight"]
                  and views["evaluated_geometry_sha256"]==proof["evaluated_geometry_sha256"],
                  "Blender rendered another edit")
        wind.need(owner.pid != proof["pid"], "Picture capture reused independent source reader process")
        reached["gui_close"]=wind.route.repair.r1.closed_owner(owner)
        owner=None
        raw = wind.pin(root/"REOPEN_VIEW.json")
        docs=neutral_boards(out,plan,views,artifact,why,source,raw)
        reached.update(status="pass",render_product=product["commit"],delivery=source,opened_file=artifact,
            real_client_images=raw,boards=docs,mapping=wind.pin(out/"PRIVATE_BIRTHS.json"))
    except Exception:
        reached["error"]=traceback.format_exc()
        print(reached["error"],flush=True)
    finally:
        if owner is not None:
            try:
                reached["gui_close"]=wind.route.repair.r1.closed_owner(owner)
            except Exception:
                reached["cleanup_error"]=traceback.format_exc()
        reached["elapsed_ns"]=wind.route.now()-started
        wind.write(out/"RESULT.json",reached)
    wind.need(reached["status"]=="pass","Blind board could not be verified")
    return reached


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("selected","technical"))
    cli.add_argument("generation",choices=("wind_review_001","wind_review_002","wind_review_003"))
    incoming=cli.parse_args()
    wind.route.ROOT,wind.route.SESSION,wind.route.SOURCE=ROOT,"wind-blind-024",PRODUCT_SOURCE
    wind.route.connect_helpers()
    print(render(ROOT/incoming.generation,incoming.mode)["status"],flush=True)
