"""Reconcile 099 ordinary requests, model-visible answers and original clickable files."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent/"m6_posed_garment_contact_095_review"))
from review import read, hash_file, checked

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099")
PIN = "39b0bf7175af30f7be5191077efa88edf26398ca"
SOURCE_DIR = "verification/m6_plugin_selected_colour_footprint_099"


def lines(path):
    with path.open("rb") as f:
        yield from map(json.loads,f)


def ordinary():
    table=read(ROOT/"engineering/ORDINARY_099_FINAL.json")
    slots=[]
    for item in table["slots"]:
        outcome=checked(item["result"])
        task=outcome.parent
        tx={v["id"]:v["params"]["arguments"] for v in lines(task/"production/TX.jsonl") if v.get("method")=="tools/call"}
        rx={v.get("id"):v for v in lines(task/"production/RX.jsonl") if v.get("id") in tx}
        projected=[]
        for c in item["wire"]:
            receipt=read(checked(c["wire"]))
            ident=receipt["rpc_id"]
            raw=rx[ident]["result"]
            val=json.loads(raw["content"][0]["text"])
            assert tx[ident]==receipt["request"] and tx[ident]["op"]==c["op"]
            assert val==receipt["value"] and raw.get("isError",False)==receipt["is_error"]
            projected.append(dict(id=ident,op=c["op"],status=val.get("status"),reason=val.get("reason")))
        assert set(tx)=={v["id"] for v in projected}
        assert not item["native_close"]["any_listener"]
        checked(item["normal_stdio_close"])
        slots.append(dict(slot=task.parent.name,case=task.name,status=item["status"],calls=projected))
    assert len(slots)==26 and sum(len(v["calls"]) for v in slots)==table["actual_scene_business"]==99
    return slots


def local(item):
    path=(ROOT/item["relative"]).resolve()
    assert path.is_relative_to(ROOT)
    return checked(dict(item,path=str(path)))


def custody():
    index=json.loads(subprocess.check_output(["git","show",f"{PIN}:{SOURCE_DIR}/EVIDENCE.json"]))
    inventory=read(checked(index["inventory"]))
    assert index["inventory"]["sha256"]=="86d721a509b4f23e073483e48a0161f84bd94effcc4d6455ec5de0af65a561bb"
    for v in index["source_files"]:
        buf=subprocess.check_output(["git","show",f"{PIN}:{SOURCE_DIR}/{v['relative']}"])
        assert sha256(buf).hexdigest()==v["sha256"]
    paths={local(v) for v in inventory["files"]}
    assert len(paths)==len(inventory["files"])==inventory["entries"]==2500
    assert sum(v["bytes"] for v in inventory["files"])==inventory["file_bytes"]
    folder=ROOT/"cleanup_099_receipts"
    receipt=read(folder/"CLEANUP_RESULT.json")
    counts,kept=receipt["raw_counts"],receipt["post_clean_kept"]
    removed=[line["file"] for line in lines(folder/"ACTUAL_DELETIONS.jsonl")]
    erased={(ROOT/v["relative"]).resolve() for v in removed}
    assert len(erased)==len(removed)==counts["removed_files"] and sum(v["bytes"] for v in removed)==counts["removed_bytes"]
    assert not (erased & paths) and all(p.is_relative_to(ROOT) and not p.exists() for p in erased)
    png=blend=0
    for v in kept["retained_media"]:
        path=local(v["receipt"])
        if v["kind"]=="decoded_png":
            with Image.open(path) as im:
                im.load()
                assert list(im.size)==v["dimensions"]
            png+=1
        else:
            assert v["kind"]=="cold_blender_reopen" and v["source_preservation_rechecked"]
            log=local(v["actual_finished_cold_log"]).read_bytes()
            assert path==Path(v["result"]["source"]) and v["result"]["meshes"] and len(log)>0
            blend+=1
    assert not kept["final_process_port_census"]["processes"] and not kept["final_process_port_census"]["listeners"]
    return dict(raw_files=len(paths),bytes=inventory["file_bytes"],raw_inventory_sha256=index["inventory"]["sha256"],
                git_files=len(index["source_files"]),deleted_files=len(removed),deleted_bytes=counts["removed_bytes"],
                decoded_png=png,cold_open_records=blend)


def formal(slot):
    d=ROOT/"consumer/formal004"/slot
    args=[]
    for w in (d/"service_wire").iterdir():
        requests={v["id"]:v["params"]["arguments"] for v in lines(w/"IN.jsonl") if v.get("method")=="tools/call"}
        for response in lines(w/"OUT.jsonl"):
            ident=response.get("id")
            if ident in requests:
                args.append((ident,requests[ident],json.loads(response["result"]["content"][0]["text"])))
    posted,=[v for v in lines(d/"app_protocol/TX.jsonl") if v.get("method")=="turn/start"]
    prompt=read(d/"turn_1/PROMPT.json")["input"][0]["text"]
    assert posted["params"]["input"][0]["text"]==prompt
    prompt_strict="成图像素逐个保持" in prompt
    model_values=[]
    images=[]
    tool_images=[]
    strict_option_received=False
    chosen=[]
    for e in lines(d/"app_protocol/RX.jsonl"):
        item=e.get("params",{}).get("item",{})
        if e.get("method")=="item/completed" and item.get("type")=="mcpToolCall":
            chosen.append(item["arguments"])
        if e.get("method")!="rawResponseItem/completed":
            continue
        if item.get("type")=="message" and item.get("role")=="user":
            for block in item.get("content",[]):
                if block["type"]=="input_image":
                    images.append(sha256(b64decode(block["image_url"].split(",",1)[1],validate=True)).hexdigest())
        if item.get("type") not in {"function_call_output","custom_tool_call_output"}:
            continue
        for block in item.get("output",[]):
            if block.get("type")=="input_image":
                tool_images.append(sha256(b64decode(block["image_url"].split(",",1)[1],validate=True)).hexdigest())
            if block.get("type")=="input_text":
                try:
                    body=json.loads(block["text"])
                except (ValueError,TypeError):
                    continue
                if isinstance(body,dict) and "status" in body:
                    model_values.append(body)
                if isinstance(body,list):
                    strict_option_received |= any(isinstance(r,dict) and "local_refine" in r.get("name","")
                        and "if the user requires the full rendered image to stay pixel-identical" in r.get("description","")
                        for r in body)
    assert len(args)==len(chosen) and all(req in chosen for _,req,_ in args)
    assert len(images)==2 and strict_option_received and set(tool_images)==set(images)
    assessments=[(req,v) for _,req,v in args if req["op"]=="assess_skin_appearance" and "box" in req]
    assert all(req["preserve_outside_photo_pixels"] is True and v in model_values for req,v in assessments)
    previews=[v for _,req,v in args if req["op"]=="preview_skin_colour"]
    live,=previews
    assert live in model_values and live["temporary_colour_layer_restored_exactly"] and live["persistent_scene_writes"]==0
    assert live["reason"]=="original_light_pixels_changed_outside_box"
    actual=read(d/"RESULT.json")
    assert actual["native_before"]==actual["native_after"] and actual["texture_before"]==actual["texture_after"]
    assert not list((d/"delivery").glob("*.blend"))
    final=(d/"turn_1/FINAL.txt").read_text("utf-8")
    outputs=[]
    for literal in re.findall(r"\]\(([^\n)]+\.png)\)",final):
        path=Path(literal.removeprefix("/") if literal.startswith("/D:/") else literal)
        assert path.is_relative_to(d/"delivery")
        value=None
        if path.is_file():
            with Image.open(path) as im:
                im.load()
                assert im.size==(1440,1440)
            value=hash_file(path)
            assert value in images
        outputs.append(dict(path=str(path),exists=path.is_file(),matches_user_attachment=value in images))
    cost=read(d/"COSTS.json")["turns"][0]
    assert cost["business_attempts"]==len(args) and len(outputs)==2
    return dict(prompt=prompt,prompt_strict=prompt_strict,initial_raw_user_images=images,actual_scene_calls=len(args),
                strict_option_description_actually_received=strict_option_received,raw_tool_images=tool_images,
                selected_boxes=[dict(box=req["box"],strict=req["preserve_outside_photo_pixels"],proposed=v["footprint"]["proposed_texels"],
                                     trial_authorized=v["colour_edit_authorized"],reason=v["reason"])
                                for req,v in assessments],preview_measured_and_received=live["rendered_fit"]["views"]["front"]["outside_box"],
                native_and_texture_restored=True,tool_images_other_than_initial=sum(v not in images for v in tool_images),
                files_saved=0,model_literal_final_links=outputs,
                usage=cost["account_usage_delta"],seconds_to_answer=(cost["final_ns"]-cost["posted_ns"])/1e9)


def preflight_and_restoration():
    actual={}
    for name in ("s01","s02"):
        body=read(ROOT/f"consumer/app004/{name}/APP_ZERO_MODEL_ATTESTATION.json")
        checked(body["actual_app_result"])
        assert body["no_model_message"]
        files=body["actual_artifact_media_after_exit"]
        for record in files.values():
            with Image.open(checked(record)) as im:
                im.load()
                assert im.size==(1440,1440)
        actual[name]=dict(strict=body["strict"],business=len(body["actual_business"]),photo_roles=list(files),
                          status=[v["status"] for v in body["actual_business"]])
    identities={}
    for case,leaf in (("b_final_full_revert_004","NATIVE_AFTER_REVERT.json"),
                      ("b_final_half_004","NATIVE_AFTER_REVERT.json"),
                      ("b_final_strict_004","NATIVE_AFTER_REFUSED_PREVIEW.json")):
        path=ROOT/f"engineering/{case}/texture"
        before=read(path/"NATIVE_BEFORE.json")["response"]["result"]["result"]
        after=read(path/leaf)["response"]["result"]["result"]
        assert before==after and "094_NATIVE=" in before
        identities[case]=sha256(before.encode("utf-8")).hexdigest()
    return dict(app=actual,ordinary_restored_native=identities)


if __name__=="__main__":
    result=dict(ordinary=ordinary(),formal={s:formal(s) for s in ("s01","s02")},checks=preflight_and_restoration(),custody=custody())
    (HERE/"RECEIPTS.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
