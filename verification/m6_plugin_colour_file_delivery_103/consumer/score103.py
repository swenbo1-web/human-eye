"""Postflight only. Match execution ids (including wait) and literal final-answer destinations."""
from pathlib import Path
import sys
import json
import re
from urllib.parse import unquote
from unittest.mock import patch

from app103 import ROOT, CONSUMER, PLAN, HERE, read, pin, put, checked, need
import score101
import score102
import arrivals102
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_colour_protection_choice_101"))
from intake101 import emitted


def field_matches(texts, body):
    items = score101.response_fields(texts,body)
    for k in ("user_delivery","registered_originals","retained_uncertainty","image_source",
              "comparison_images","measured_effect","saved","verified","changed_texels"):
        if k not in body:
            continue
        items[k]=[idx for idx,value in enumerate(texts) if any(
            json.dumps({k:body[k]},ensure_ascii=False,separators=sep)[1:-1] in value
            for sep in (None,(",",":")))]
    return items


def score_file(slot):
    return CONSUMER/"m001"/slot/"NATURAL_103_SCORE.json"


def store(path, value):
    if not path.exists():
        put(path,value)
    else:
        need(read(path)==json.loads(json.dumps(value)), f"Changed audit {path}")


def links(leaf, table):
    # Independently of the older receipt decoder, resolve only Markdown destinations in the user's answer.
    fn=leaf/"turn_1/FINAL.txt"
    text=fn.read_text(encoding="utf8") if fn.exists() else ""
    matches=re.findall(r"\[[^\]]*\]\(([^)\n]+)\)",text)
    public={}
    responses=[]
    for channel in (leaf/"service_wire").glob("*/OUT.jsonl"):
        with channel.open("rb") as f:
            for raw in map(json.loads,f):
                blocks=raw.get("result",{}).get("content",[])
                if not blocks or "text" not in blocks[0]:
                    continue
                t=blocks[0]["text"]
                body=json.loads(t)
                delivery=body.get("user_delivery",{})
                record=dict(id=raw.get("id"),status=body.get("status"),chars=len(t),
                    bytes=len(t.encode()),content_png_count=sum(b["type"]=="image" for b in blocks),
                    first_positions={k:t.index('"'+k+'"') for k in ("user_delivery","registered_originals",
                        "comparison_images","retained_uncertainty","protection_choice") if k in body},
                    delivery=delivery)
                responses.append(record)
                if delivery.get("status")=="complete":
                    proof=body if "verified" in body else body["verification"]
                    need(proof["verified"] and proof["saved"] and proof["saved_file_unchanged"]
                         and proof["operation_id"]==body["operation_id"]
                         and len(delivery["links"])==5,"Invalid proof")
                    need(not public or public==delivery["links"],"Inconsistent packages")
                    public=delivery["links"]
    files={k:pin(v) for k,v in public.items()}
    for p in files.values():
        dest=checked(p)
        need(dest.resolve().is_relative_to(leaf/"delivery") and dest.stat().st_nlink==1,"Unexpected identity")
    result=[]
    for dest in matches:
        plain=unquote(dest.strip('<>'))
        plain=re.sub('^/(?:/)?(?=[A-Za-z]:/)', '', plain)
        value=Path(plain)
        role=next((k for k,v in public.items() if value==Path(v)),None)
        ok=value.is_absolute() and value.resolve().is_relative_to(leaf) and value.is_file()
        result.append(dict(literal=dest,role=role,open=ok,file=pin(value) if ok else None))
    same_originals={k:files[k]["sha256"]==s["sha256"] for k,s in
        zip(("registered_front","registered_oblique"),table["manifest"]["photos"],strict=True) if k in files}
    roles=sorted({i["role"] for i in result if i["role"] and i["open"] and i["file"]==files[i["role"]]})
    return dict(final=pin(fn) if fn.exists() else None,all_links=result,opened_review_roles=roles,
                checked_files=files,registered_exact=same_originals,wire=responses)


def run(i):
    plan=read(PLAN)
    slot=plan["slots"][i]
    leaf=CONSUMER/"m001"/slot
    path=score_file(slot)
    single=plan | {"manifest":plan["manifest"] | {"photos":plan["manifest"]["photos"][i]}}
    def save(filename,value):
        need(filename.parent==leaf,"Other session")
        store(path,value)
        return pin(path)
    if not path.exists():
        with patch.multiple(score101,ROOT=ROOT,CONSUMER=CONSUMER,PLAN=PLAN,put=save,
                            read=lambda p:single if p==PLAN else read(p)):
            score101.audit(i)
    with patch.multiple(score102,receipt=score_file,ROOT=ROOT):
        literal=score102.links(slot,single)
    store(leaf/'ORIGINAL_VS_RGB.json',literal)
    src=emitted(leaf)
    store(leaf/"DIRECT_FRAMES.json",src)
    with patch.object(arrivals102,"response_fields",field_matches):
        arrival=arrivals102.audit(leaf,src)
    store(leaf/"ACTUAL_INPUT_WITH_WAIT.json",arrival)
    opened=links(leaf,single)
    store(leaf/"USER_FILES.json",opened)
    print(slot,"attachments",read(path)["original_attachments_exact"],"literal",opened["opened_review_roles"])
    for row in arrival["rows"]:
        print(row['op'],row['status'],row['exact_order_at'],
              [(event["wait_cell"],event["seconds"],[k for k,v in event["exact"].items() if v])
               for event in row['frames']])


if __name__=="__main__":
    for which in sys.argv[1:]:
        assert which in ("1","2")
        run(int(which)-1)
