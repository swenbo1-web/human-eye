"""Audit a real stock M4 child all the way through an ordinary M6 response."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json

import numpy as np
from PIL import Image

from point083 import equal_point,xy
from trial_images083 import pin,read,wire
from handoff082 import M4_PINNED_SOURCE,REPROJECTION_TOLERANCE_MM,checked_native_pick


OP = "reinspect_reference_point"


def signed_image(block):
    payload=b64decode(block["data"],validate=True)
    with Image.open(BytesIO(payload)) as picture:
        picture.load()
        size=list(picture.size)
        if picture.format!="PNG" or block.get("mimeType")!="image/png" or block.get("type")!="image":
            raise ValueError("Original child photo is not a PNG")
    return {"sha256":sha256(payload).hexdigest(),"bytes":len(payload),"size":size}


def ordinary_child_image(request,body,raw,assets):
    if request.get("arguments",{}).get("op")!=OP:
        raise ValueError("Only the reinspect operation transports a new M4 image")
    view=body.get("oblique") or {}
    frame=view.get("frame") or {}
    indices=[index for index,chunk in enumerate(raw.get("content",[])) if chunk.get("type")=="image"]
    if not indices:
        if "original_png" in view:
            raise ValueError("Published M4 photo was missing in the ordinary result")
        return []
    if indices!=[view.get("image_content_index")]:
        raise ValueError("Ordinary child image had no matching content index")
    picture=signed_image(raw["content"][indices[0]])
    source=wire.checked(view["original_png"])
    if picture["sha256"]!=frame["image_sha256"] or picture["size"]!=view["camera"]["size_px"] or \
            not source.is_relative_to(wire.ROOT.resolve()) or pin(source)["sha256"]!=picture["sha256"]:
        raise ValueError("Published child image, actual ordinary image, and frame identity disagree")
    return [{"op":OP,"source":"current","role":"caller_selected_native_child","image_ref":frame["image_ref"],
             "native_frame":frame,"native_frame_bound":True,"preview_ref":None,"file":pin(source),
             "declared_matching_png":True,"registered_source_verified":False,"registered_image_refs":[],
             "content_index":indices[0],**picture}]


def _records(path):
    return list(wire.lines(path)) if path.is_file() else []


def stock_identity(folder):
    requests=[row for _,row,_ in _records(folder / "STOCK_TX.jsonl") if row.get("method")=="initialize"]
    if len(requests)!=1:
        return None
    ident=requests[0]["id"]
    response=[(index,row,line) for index,row,line in _records(folder / "STOCK_RX.jsonl") if row.get("id")==ident and "result" in row]
    if len(response)!=1:
        return None
    index,result,line=response[0]
    identity=(result["result"].get("_meta") or {}).get("human_eye") or {}
    if identity.get("source_sha256")!=M4_PINNED_SOURCE or identity.get("production_mode") is not True:
        return None
    return {"source_sha256":identity["source_sha256"],"production_mode":True,"exact_stock_initialize_row":index,
            "exact_stock_initialize_sha256":sha256(line).hexdigest(),"wire":pin(folder / "STOCK_RX.jsonl")}


def verified_subpick(raw,caster,launch):
    raw=raw or {}
    authentic=raw.get("binding",{}).get("runtime_source_sha256")
    if authentic or not launch:
        return checked_native_pick(raw,caster.nomination)
    binding=raw.get("binding") or {}
    filled={**raw,"binding":{**binding,"runtime_source_sha256":launch["source_sha256"]}}
    return {**checked_native_pick(filled,caster.nomination),"native_mesh_binding":binding,"runtime_source_attested_by_stock_initialize":launch}


def _photo(body,reply):
    cards=[card for card in body.get("registered_frame_pick",[]) if card["frame"]["image_ref"].startswith("native-appearance-image:")]
    if len(cards)!=1:
        return None
    card=cards[0]
    content=reply["content"]
    got=signed_image(content[card["native_content_block_index"]])
    appearance=body.get("facts",{}).get("native_appearance",{})
    camera=appearance.get("camera")
    if not (camera and camera["size_px"]==got["size"] and [card["width"],card["height"]]==got["size"] and
            card["frame"]["image_sha256"]==got["sha256"] and appearance.get("render_restored") is True):
        raise ValueError("M4 stock photo, restored native camera, and frame identity differ")
    return {"frame":card["frame"],"camera":camera,"photo":got,"content_index":card["native_content_block_index"]}


def captured_stock(leaf):
    costs=leaf / "INTERNAL_M4_BUSINESS.json"
    if not costs.is_file():
        return None,[]
    ledger=read(costs)
    children=[]
    launches={}
    for row in ledger["nested_calls"]:
        path=leaf / "inside_m4" / str(row["wrapper_pid"])
        if path not in launches:
            launches[path]=stock_identity(path)
        query=json.loads(row["request_id"])
        requests=[(line,item) for _,item,line in _records(path / "STOCK_TX.jsonl")
                  if item.get("id")==query and item.get("method")=="tools/call" and sha256(line).hexdigest()==row["request_sha256"]]
        replies=[(line,item) for _,item,line in _records(path / "STOCK_RX.jsonl")
                 if item.get("id")==query and sha256(line).hexdigest()==row["reply_sha256"]]
        if len(requests)!=int(row["sent_ns"] is not None) or len(replies)!=int(row["reply_ns"] is not None):
            raise ValueError("Actual nested M4 stock wire differs from counted business")
        proof={**row,"exact_stock_tx":len(requests)==1,"exact_stock_rx":len(replies)==1,"stock_runtime":launches[path],
               "wire":{key:pin(path / key) for key in ("STOCK_TX.jsonl","STOCK_RX.jsonl") if (path / key).is_file()}}
        if requests:
            proof["actual_arguments"]=requests[0][1]["params"]["arguments"]
        if replies:
            raw=replies[0][1]["result"]
            body=json.loads(wire.text_block(raw))
            proof["stock_status"]=body.get("status")
            proof["body"]=body
            proof["photo"]= _photo(body,raw) if any(chunk.get("type")=="image" for chunk in raw.get("content",[])) else None
            proof["stock_error"]=bool(raw.get("isError"))
        children.append(proof)
    # Keep setup qualification, formal attempts, dispatch and return distinct.
    report={"meter":pin(costs),"cap":ledger["cap"],"formal_outer_admitted":ledger["formal_outer_admitted"],
            "formal_nested_admitted":ledger["formal_nested_admitted"],"formal_nested_sent":ledger["formal_nested_sent"],
            "formal_nested_replied":ledger["formal_nested_replied"],"parents":ledger["parents"]}
    return report,children


def parents_by_execution(ledger,routes):
    if ledger is None:
        return {}
    parents={row["sequence"]:row for row in ledger["parents"]}
    attached={}
    for route in routes:
        for row in route["records"]:
            number=row.get("reinspection_parent_sequence")
            if number is None or number not in parents:
                continue
            parent=parents[number]
            if row["parameter_sha256"]!=parent["outer_sha256"] or not row["stock_transmit_wire_exact"]:
                raise ValueError("Nested tools did not bind to their actual stock M6 parent wire")
            for execution in row["matched_model_execution_ids"]:
                if execution in attached:
                    raise ValueError("One observed execution cannot own two nested chains")
                attached[execution]=parent
    return attached


def claimed_native(point,caster,original=None):
    if not isinstance(point,dict) or not isinstance(point.get("world_m"),list) or not isinstance(point.get("barycentric"),list):
        return None
    triangle,weights=point.get("triangle"),point["barycentric"]
    if type(triangle) is not int or not 0<=triangle<len(caster.nomination.faces):
        return None
    using=caster.nomination.material_point(triangle,weights)
    ordered=next((point.get(name) for name in ("ordered_vertices","vertices","source_vertices") if point.get(name) is not None),None)
    distance=float(np.linalg.norm(np.asarray(point["world_m"])*1000.-using["independent_world_mm"]))
    result={**using,"declared_vertices":ordered,"claimed_actual_world_error_mm":distance,
            "same_order_when_reported":ordered is None or ordered==using["ordered_vertices"],
            "claimed_world_and_native_triangle_consistent":distance<=REPROJECTION_TOLERANCE_MM and
                 (ordered is None or ordered==using["ordered_vertices"])}
    if original is not None:
        result["compared_to_exact_selection"]=equal_point(original,result)
    return result


def continuous_proof(call,caster,parent,children,events):
    value=call["body"]
    by_mode=call["arguments"].get("target")
    original=caster.original_point(by_mode)
    measured=claimed_native(value.get("original"),caster,original)
    photo=value.get("oblique") or {}
    front=value.get("observer_front") or {}
    exact_pixels=value.get("requested_original") or {}
    identity=call["execution_id"]
    received=[{**{key:event[key] for key in ("at_ns","rx_offset","size","sha256")},
              "role":"caller_selected_native_child"} for event in events["model_images"] if any(
              known["execution_id"]==identity and known["role"]=="caller_selected_native_child" for known in event["match"])]
    reply_text=[event for event in events["model_text"] if event["execution_id"]==identity]
    status=call["status"]
    done={"execution_id":identity,"status":status,"reason":value.get("reason"),"arguments":call["arguments"],"actual_selection":original,
          "ordinary_returned_selection":exact_pixels,"ordinary_declared_original":measured,"stock_parent":parent,"actual_child_calls":children,
          "model_received_child_png":received,"model_received_ordinary_body":reply_text,"current_address":value.get("current_address"),
          "actual_work":value.get("work"),"authorizes_writing":value.get("geometry_edit_authorized") is True,
          "same_surface_in_continuous_oblique_verified":False,"historical_relation":value.get("historical_relation"),
          "model_visible_unsupported_optics":not bool(received)}
    if not (front and photo.get("camera")):
        return done
    appearances=[child for child in children if child.get("photo") and child["photo"]["frame"]==front["frame"]]
    frames=[child for child in children if child.get("photo") and child["photo"]["frame"]==photo["frame"]]
    repicks=[child for child in children if child.get("body",{}).get("frame")==photo["frame"] and child["body"].get("hit")]
    actual_frame=frames[0]["photo"] if len(frames)==1 else None
    raw_bind=(frames[0]["body"].get("oblique_observation") or {}) if actual_frame else {}
    fresh=bool(len(appearances)==1 and actual_frame and len(repicks)==1 and parent and
         appearances[0]["photo"]["camera"]==front["camera"] and actual_frame["camera"]==photo["camera"] and
         raw_bind.get("prior_frame")==front["frame"] and raw_bind.get("new_frame")==photo["frame"] and
         photo["frame"]!=front["frame"] and raw_bind.get("status")=="observed_same_surface" and
         any(png["sha256"]==actual_frame["photo"]["sha256"] for png in call["images"]))
    first,second=(item.get("raster_observation") or {} for item in (front,photo))
    names = ("column","row")
    parent_pixel=[first["pixel"][key] for key in names] if isinstance(first.get("pixel"),dict) else None
    child_pixel=[second["pixel"][key] for key in names] if isinstance(second.get("pixel"),dict) else None
    front_rays=caster.placed_rays(front["camera"],original,parent_pixel)
    child_rays=caster.placed_rays(photo["camera"],original,child_pixel)
    independent_parent=verified_subpick(raw_bind.get("prior_pick",{}),caster,frames[0].get("stock_runtime")) if raw_bind else None
    independent_pixel=checked_native_pick(repicks[0]["body"],caster.nomination) if len(repicks)==1 else None
    continuous=claimed_native(photo.get("original_continuous_ray"),caster,original)
    affirmative= (status=="point_reinspected" and fresh and front_rays.get("continuous_vs_original",{}).get("same_native_material_point") and
         child_rays.get("continuous_vs_original",{}).get("same_native_material_point") and
         continuous and continuous["compared_to_exact_selection"]["same_native_material_point"] and
         continuous["claimed_world_and_native_triangle_consistent"] and independent_parent and independent_parent.get("eligible") and
         independent_pixel and independent_pixel.get("eligible") and measured and measured["compared_to_exact_selection"]["same_native_material_point"] and
         measured["claimed_world_and_native_triangle_consistent"] and value.get("current_address")==exact_pixels and
         xy(exact_pixels.get("pixel"))==original.get("continuous_pixel"))
    return {**done,"exact_real_m4_child_ink":fresh,"independent_actual_front":front_rays,
            "independent_actual_child":child_rays,"independent_stock_parent_pick":independent_parent,
            "independent_stock_child_pick":independent_pixel,"declared_child_continuous":continuous,
            "same_surface_in_continuous_oblique_verified":bool(affirmative),
            "new_native_frame_actually_received":bool(fresh and received),"oblique_publication":photo.get("original_png")}
