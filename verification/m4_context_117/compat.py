"""Verify the relocated release against sealed prompts and the public M6 examples. No new choices."""
from collections import Counter
import itertools
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from measure import TOPICS, add_text, canonical, check_pixels, expanded, need, raw, read, save, sha, tight
from scoring import codecs, load, opened
from run_case import FORMATS, read_question

M6="7ef9614b58e8ab7e8dd12b7f651f728d495b27e7:verification/m6_evidence_brief_116/EXAMPLES.json"
M6_SUM="2bc6d47c62c6d5aae956ad047fedfacea77cfb0ae849454dba044405cdc63bae"


def examples(enc):
    from human_eye_plugin.reference_brief import _Brief
    from human_eye_plugin.review_input import model_report
    blob=subprocess.check_output(["git","show",M6],cwd=HERE)
    need(sha(blob)==M6_SUM,"different_examples")
    results=Counter()
    for key,pages in json.loads(blob).items():
        head=pages["summary"]
        root={k:head[k] for k in ("status","reason","health","read_only","writes","trial_authorized",
              "geometry_edit_authorized","view","positive_depth","chord_is_target") if k in head}
        root.update(schema=head["source"],current=pages["stations"]["current"],
                    reference=pages["reference"]["reference"],estimate=pages["limits"]["estimate"])
        if root["estimate"] is not None:
            root["estimate"]=dict(root["estimate"],**pages["reference"]["estimate"])
        brief=_Brief(canonical((root,head["calls"])))
        need(brief.summary()==head and all(brief.detail(k)==pages[k] for k in TOPICS),"reconstruction")
        results.update(dict(cases=1, estimates=int(head["estimate"] is not None),
                            no_primary=int(head["primary"] is None)))
        add_text(results,"old_summary",head,enc)
        for subset in itertools.product((False,True),repeat=3):
            keys=[k for k,flag in zip(TOPICS,subset) if flag]
            values=[]
            for fmt in FORMATS:
                req=model_report(brief,*keys,format=fmt)
                need(req.image_pixels==0 and len(req.content)==1 and req.input_bytes==len(tight(req.messages)),
                     "unexpected_content")
                values.append(req.content[0]["text"])
                results["messages"]+=1
            need(len(set(values))==1,"adapter_difference")
            doc=json.loads(values[0])
            need(all(doc[k]==head[k] for k in ("status","reason","health","read_only","writes",
                  "trial_authorized","geometry_edit_authorized")),"guard")
            if not keys:
                need(all(doc[k]==head[k] for k in ("primary","reference","estimate")),"summary")
                add_text(results,"new_summary",values[0],enc)
            if "stations" in keys:
                need(expanded(doc.get("current"))==root["current"],"line")
            if "reference" in keys:
                need(expanded(doc["reference"])==root["reference"],"anchor")
            if all(subset):
                need(doc["estimate"]==root["estimate"],"limits")
                add_text(results,"new_all",values[0],enc)
            if key=="neighbour":
                need(doc["reference"]["anchor_index"]==4 and head["primary"]["index"]==2
                     and (doc["estimate"]["station_depth_change_mm"][2] is None
                     if "reference" in keys else doc["estimate"]["primary_depth_change_mm"] is None),
                     "neighbour_not_primary")
    return dict(results)


def window(path):
    from human_eye_plugin.assisted_focus import GRID_POLICY, menu_for, selection
    from human_eye_plugin.photo_choice import photo_choice
    from human_eye_plugin.prepared_review import _contextual_summary
    from human_eye_plugin.reference_brief import _Brief
    from human_eye_plugin.review_input import _input

    def data(file):
        return json.loads(file.read_bytes())

    folder=path/"interaction"
    workspace=path/"cold/workspace"
    obs=data(workspace/"m4_actual/OBSERVATION.json")
    intent=data(workspace/"INTENT.json")
    wire=data(folder/"WIRE.json")
    page=data(folder/"QUESTION.json")
    answer=data(folder/"ANSWER.json")
    frame=raw(wire["image"])
    need(wire["image"]==obs["current"]["views"]["front"]["file"],"source")
    box=obs["request"]["region_xyxy_px"]
    menu=menu_for("",sha(frame),box,policy=GRID_POLICY)
    fmt=wire["format"]
    cap=wire["pixels"]
    size=wire["model_bytes"]
    calls=[]

    def ask(q):
        doc,png=read_question(q,fmt)
        need(doc==page and sha(tight(q.messages))==wire["wire_sha256"]
             and sha(png)==wire["png_sha256"] and q.input_bytes==size
             and q.image_pixels==check_pixels(png,frame,wire["preview"],box)==cap,"replay_mismatch")
        calls.append(True)
        return q.answer(answer)

    def replay(n,p):
        cb=photo_choice(ask,intent=json.loads(page["text"])["task"],format=fmt,
                        preview=wire["preview"],structured=wire["structured"],max_bytes=n,max_pixels=p)
        choice=selection(menu,cb(menu,frame))
        need(choice["choice"]==intent["choice"] and cb.presentation==intent["presentation"],"identity")
    for n,p,reason in ((size-1,cap,"model_input_too_large"),(size,cap-1,"model_preview_too_many_pixels")):
        try:
            replay(n,p)
        except ValueError as err:
            need(reason in str(err),"wrong_rejection")
        else:
            raise AssertionError("missing_rejection")
    need(not calls,"transport_before_guard")
    replay(size,cap)
    need(len(calls)==1,"transport_count")
    reg=data(workspace/"REGION.json")
    brief=_Brief(canonical((reg["numbers"],reg["calls"])))
    focus=_contextual_summary(intent,obs,brief.summary())["focus"]
    texts=data(folder/"TEXT.json")
    for name,topics in (("main",()),("line",("stations",)),("line",TOPICS)):
        expected=texts[name]
        q=_input(brief,topics,focus,fmt,expected["wire_bytes"])
        need(q.input_bytes==expected["wire_bytes"] and q.content[0]["text"]==expected["text"]
             and q.image_pixels==0 and sha(tight(q.messages))==expected["wire_sha256"],"changed_fact")
    return Counter(views=1, early_pixel_rejection=1,early_byte_rejection=1,
                   questions_identical=1, reports_identical=2,
                   full_area_above_region_cap=int(cap>352*352))


def verify(root, install_folder, key):
    from human_eye_plugin.runtime_identity import runtime_identity
    state=load(root/"LOCKED.json",key)
    order=load(root/"SCHEDULE.json",state["schedule"])
    need(len(order["batches"])==20 and len(state["methods"])==80,"wrong_order")
    verified=json.loads((install_folder/"VERIFIED.json").read_bytes())
    need(verified["source_sha256"]==runtime_identity()["source_sha256"],"wrong_build")
    totals=Counter()
    for i,rec in enumerate(state["methods"],1):
        original=opened(rec)
        need(original["code"]==0,"incomplete")
        directory=root/"windows"/("Q%03d"%i)
        need(Path(rec["path"])==directory.with_suffix(".done"),"binding")
        for f in original["files"]:
            raw(f)
        totals.update(window(directory))
    return dict(installation=verified,locked_sha256=key, replay=dict(totals),
                examples=examples(codecs(root)),examples_sha256=M6_SUM,
                new_blender_sessions=0, new_choices=0)


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolation")
    root,install_folder=map(Path,sys.argv[1:3])
    installation=read(json.loads((install_folder/"INSTALL_PIN.json").read_bytes()))
    sys.path.insert(0,installation["installation"])
    result=verify(root, install_folder,sys.argv[3])
    save(result,root/"COMPAT.json")
    print(json.dumps(result,indent=2))
