"""Read sealed 116 owner replies without reopening a scene. Emit aggregate counts only."""
import base64
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
INDEX = "62d83d0ce66b636815150cefbadbb4894e2a7d70f34446b16b66ad0866710ee4"
AGENTS = "d004784f8bd2af8a78400a8f4f0584b875e205b24814b8b80e1fa1bc4bbbfdc6"
TOPICS = ("stations", "reference", "limits")


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return sha256(raw).hexdigest()


def tight(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def verified(path, proof):
    data = path.read_bytes()
    need(sha(data) == proof, "different_bytes")
    return json.loads(data)


def raw(pin):
    path = Path(pin["path"])
    need(path.resolve(strict=True) == path, "unexpected_path")
    data = path.read_bytes()
    need(len(data) == pin["bytes"] and sha(data) == pin["sha256"], "broken_pin")
    return data


def read(pin):
    return json.loads(raw(pin))


def add_text(counter, prefix, s, codecs):
    if type(s) is not str:
        s = tight(s).decode("utf8")
    counter[prefix+"_bytes"] += len(s.encode("utf8"))
    for enc in codecs:
        counter[prefix+"_"+enc.name] += len(enc.encode_ordinary(s))


def check_pixels(data, original, view, box):
    with Image.open(BytesIO(original)) as a, Image.open(BytesIO(data)) as b:
        a.load()
        b.load()
        pixels = a if view == "full" else a.crop(box)
        need((b.size,b.mode,b.tobytes())==(pixels.size,pixels.mode,pixels.tobytes()), "changed_pixels")
        need(set(b.info) <= {"srgb","gamma","chromaticity"} and
             all(a.info.get(k)==b.info.get(k) for k in ("srgb","gamma","chromaticity")), "metadata")
        return b.width*b.height


def question_metrics(q, fmt, original, view, box, codecs):
    from inspect_one import read_question
    page, picture = read_question(q,fmt)
    size = check_pixels(picture,original,view,box)
    schema = page["schema"]
    cost = len(tight(q.messages)) + (len(tight(schema)) if schema is not None else 0)
    need(cost==q.input_bytes, "wire_size")
    item = Counter(photos=1,pixels=size,png_bytes=len(picture),message_schema_bytes=cost)
    add_text(item,"prompt",page["text"],codecs)
    if schema is not None:
        add_text(item,"schema",schema,codecs)
    return item, picture


def photo(original, obs, lock, intent, drawings, codecs):
    """Bind the old model packet to its exact SHA, then vary only the presentation."""
    from human_eye_plugin.agent_adapters import _user_message
    from human_eye_plugin.assisted_focus import GRID_POLICY, menu_for, selection
    from human_eye_plugin.photo_choice import photo_choice
    keys = {Path(x["path"]).name:x for x in read(lock)["files"]
            if Path(x["path"]).parent.name=="interaction"}
    page, contract, answer = [read(keys[n+".json"]) for n in ("QUESTION","WIRE","ANSWER")]
    fmt = contract["format"]
    prompt, schema = page["text"], page["schema"]
    old = [_user_message(fmt,prompt,("image/png",base64.b64encode(original).decode("ascii")))]
    need(sha(tight(old)) == contract["wire_sha256"] and len(tight(old))==contract["message_bytes"]
         and raw(contract["image"])==original and len(tight(page))==contract["prompt_bytes"],
         "wrong_old_packet")
    box = obs["request"]["region_xyxy_px"]
    old_prompt = json.loads(prompt)
    archive = drawings["original"]
    with Image.open(BytesIO(original)) as im:
        archive.update(dict(photos=1,pixels=im.width*im.height,png_bytes=len(original),
                        file_tags=int("File" in im.info),exif_tags=int("exif" in im.info),
                        message_schema_bytes=len(tight(old))+(len(tight(schema)) if schema else 0)))
    add_text(archive,"prompt",prompt,codecs)
    if schema:
        add_text(archive,"schema",schema,codecs)
    menu = menu_for("", sha(original), box, policy=GRID_POLICY)
    for view in ("full","region"):
        def ask(q):
            row, _ = question_metrics(q,fmt,original,view,box,codecs)
            text=json.loads(q.content[0]["text"])
            need(q.output_schema==schema and ("frame" in text)==(view=="region"), "changed_menu")
            if view=="full":
                need(text==old_prompt, "different_full_question")
            drawings[view].update(row)
            # Retain the old decision for identity checks only. No new decision is claimed.
            return q.answer(answer)

        question = old_prompt["task"]
        if view == "region":
            question = question.replace("给出的百分比相对整幅照片。","")
        choose = photo_choice(ask,intent=question,format=fmt,structured=contract["structured"],preview=view)
        pick = selection(menu,choose(menu,original))
        need(pick["choice"]==intent["choice"] and pick["grid_xy"]==obs["work"]["selection"]["grid_xy"],
             "wrong_grid_identity")


def expanded(table):
    if table is None or table["stations"] is None:
        return table
    columns = table["stations"]
    rows = [dict(zip(columns,r)) for r in zip(*columns.values(),strict=True)]
    return dict(table,stations=rows)


def measure_report(region, obs, intent, stats, codecs, saved=None):
    from human_eye_plugin.prepared_review import _contextual_summary
    from human_eye_plugin.reference_brief import _Brief
    from human_eye_plugin.review_input import _input

    numbers, calls = region["numbers"], region["calls"]
    brief = _Brief(canonical((numbers,calls)))
    header = brief.summary()
    pages = {k:brief.detail(k) for k in TOPICS}
    if saved is not None:
        need(saved==dict(summary=header,pages=pages),"old_brief_mismatch")
    focus = _contextual_summary(intent,obs,header)["focus"] if intent else None
    new = {}
    for key, topics in (("primary",()),("stations",("stations",)),("all",TOPICS)):
        packet = _input(brief,topics,focus,"mcp",None)
        need(len(packet.messages)==len(packet.content)==1 and packet.content[0]["type"]=="text"
             and len(tight(packet.messages))==packet.input_bytes,"wrong_report_cost")
        s = packet.content[0]["text"]
        need(all(k not in s for k in ("sha256","world_m","port_number","menu_id","session_id",
             "file_path","png","host_port","image_ref","photo_ref","base64","ordered_vertices")),
             "private_field")
        add_text(stats,"new_"+key,s,codecs)
        new[key] = json.loads(s)
    for key in ("health","status","reason","trial_authorized","geometry_edit_authorized","writes","read_only"):
        need(all(b[key]==numbers[key] for b in new.values()), "authority")
    need(all(new["primary"][k]==header[k] for k in ("primary","reference","estimate"))
         and all(row.get("focus")==focus for row in new.values())
         and expanded(new["all"].get("current"))==numbers["current"]
         and expanded(new["all"]["reference"])==numbers["reference"]
         and new["all"]["estimate"]==numbers["estimate"],"changed_measurements")
    add_text(stats,"numbers",numbers,codecs)
    add_text(stats,"brief",header,codecs)
    add_text(stats,"with_focus",dict(header,focus=focus) if focus else header,codecs)
    for page in (header,*pages.values()):
        add_text(stats,"brief_plus_pages",page,codecs)
    stats.update(dict(cases=1,measured=int(numbers["status"]=="measured"),
                      estimates=int(numbers["estimate"] is not None),
                      m4=calls["m4"], m6=calls["m6"]))


def wire_text(m4, m6, picture, stats, codecs):
    """Rebuild tool replies, never infer that owners forwarded these to a model."""
    encoded=base64.b64encode(picture).decode("ascii")
    pic=dict(type="image",mimeType="image/png",data=encoded)
    for service,rows in (("m4",m4),("m6",[r for r in m6["records"] if "text" in r])):
        for i,rec in enumerate(rows):
            reply=dict(content=[dict(type="text",text=rec["text"])],isError=False)
            image=rec.get("photo_sha256") or (rec.get("images") and rec["images"][0]["sha256"])
            if image:
                need(sha(picture)==image,"unexpected_image")
                reply["content"].append(pic)
                stats[service+"_photos"]+=1
                stats[service+"_png_bytes"]+=len(picture)
            if service=="m4":
                reply=dict(jsonrpc="2.0",id=i+1,result=reply)
                key=rec["canonical_reply_sha256"]
            else:
                key=rec["result_sha256"]
            need(sha(canonical(reply))==key,"different_original_rpc")
            add_text(stats,service+"_internal_text",rec["text"],codecs)


def replay(path, codecs):
    src=verified(path/"ORIGINALS.json",INDEX)
    decisions=verified(path/"study/AGENT_LOCK.json",AGENTS)["records"]
    checks=defaultdict(Counter)
    pictures=defaultdict(Counter)
    for route,row in src["sessions"].items():
        arm=route.split("/")[1] if route.startswith("study/") else "development"
        stats=checks[arm]
        record = row["handoff"]
        obs=read(row["m4"]["OBSERVATION"])
        reg=read(record["REGION.json"])
        intent=read(record["INTENT.json"]) if "INTENT.json" in record else None
        current=obs["current"]
        original=raw(current["views"]["front"]["file"])
        m6=read(record["M6.json"])
        m4=[read(row["m4"]["RPC_0"+x]) for x in ("1","2")]
        need(reg["calls"]==row["recorded_calls"]==dict(m4=len(m4),m6=m6["calls"]), "wrong_calls")
        wire_text(m4,m6,original,stats,codecs)
        measure_report(reg,obs,intent,stats,codecs,read(record["BRIEF.json"]) if "BRIEF.json" in record else None)
        if arm=="agent":
            photo(original,obs,decisions[route.split("/")[2]],intent,pictures,codecs)
    total=sum((checks[k] for k in ("agent","v2","designated")), Counter())
    need(total["cases"]==120 and total["measured"]==103 and total["numbers_bytes"]==198461
         and total["brief_bytes"]==72883 and total["brief_plus_pages_bytes"]==380254
         and total["m4_photos"]==120 and total["m6_photos"]==515
         and checks["development"]["cases"]==25 and pictures["original"]["photos"]==40
         and pictures["original"]["png_bytes"]==14438661,"different_116")
    return dict(pictures=dict(pictures), arms=dict(checks), total_120=total,
                tokenizer=[c.name for c in codecs], questions_reanswered=0, model_api_calls=0)


def save(result, path):
    if path.exists():
        need(json.loads(path.read_bytes())==result,"report_changed")
        return
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,sort_keys=True,indent=2)
        f.write("\n")


if __name__=="__main__":
    from os import environ
    inputs, package, deps, dest=map(Path,sys.argv[1:])
    sys.path.insert(0,str(HERE.parent/"m4_grounded_choice_116"))
    installation=read(json.loads((package/"INSTALL_PIN.json").read_bytes()))
    sys.path.insert(0,installation["installation"])
    sys.path.insert(1,str(deps/"python"))
    environ["TIKTOKEN_CACHE_DIR"]=str(deps/"encodings")
    import tiktoken
    from human_eye_plugin.runtime_identity import runtime_identity
    need(runtime_identity()["source_sha256"]==installation["source_sha256"],"wrong_installation")
    out=replay(inputs,[tiktoken.get_encoding(k) for k in ("o200k_base","cl100k_base")])
    save(out,dest)
    print(json.dumps(out["pictures"]))
    print(json.dumps(out["total_120"]))
