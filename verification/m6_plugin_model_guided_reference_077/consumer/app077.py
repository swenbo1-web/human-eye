"""Qualify the existing ordinary client and run each fixed 077 question only once."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

import relay077 as relay
import app076 as legacy


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077")
ARCHIVE = ROOT.parent / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
ORDER = ("artec_A", "artec_B", "wind_B", "wind_A")
PROMPT = ("看看这份角色眼下皮肤的起伏和到脸颊的过渡。你可以查看现稿和提供的参考资料，说明哪一处值得关注、可以借用什么。"
          "如果依据足够，请在许可范围内试一笔，看过同稿的全脸和近景再决定保留还是撤回；"
          "依据不足就保留现稿，说明能判断到哪里。请保护睑缘、另一眼和其余正常皮肤。")
WINDOW_NS = 480_000_000_000
old, host, TOOL = legacy.old, legacy.host, legacy.TOOL
need, pin, put, read = old.need, old.pin, old.put, old.read


def checked(record):
    path = Path(record["path"])
    need(pin(path) == record, "Frozen input changed")
    return path


def make_plan(args):
    need(args.product and args.artec_gallery and args.wind_gallery and args.engineering and args.operator_picks,
         "Exact product, gallery and physical gate inputs required")
    templates = {"artec":args.artec_recipe,"wind":args.wind_recipe}
    sources = {"artec": ARCHIVE / "artec_input/CURRENT.blend",
               "wind": Path(read(ARCHIVE / "wind/construct_001/SOURCES.json")["source"]["path"])}
    gallery = {"artec": args.artec_gallery, "wind": args.wind_gallery}
    cases = {}
    for case in ("artec","wind"):
        template = read(templates[case])
        template = template.get("local_refine",template)
        asset = pin(sources[case])
        need(asset["sha256"] == template["input_sha256"], "Different declared and evaluated input")
        registration = template["expression_repair" if case == "artec" else "same_side_review"]["observation"]
        fixed = {"asset":asset,"session":template["session_id"],"recipe":pin(templates[case]),
                 "gallery":pin(gallery[case]),"registration":{"object_name":registration["object_name"]},"case":case}
        for group in "AB":
            cases[case+"_"+group] = {**fixed,"arm":group}
    return {"order":list(ORDER),"cases":cases,"product":pin(args.product),"engineering":pin(args.engineering),
            "operator_picks":pin(args.operator_picks),"model":"gpt-5.6-sol","effort":"medium","prompt":PROMPT,
            "tool_budget":relay.CAP,"absolute_window_ns":WINDOW_NS}


def configure(leaf,owner,support,source,identity,lane):
    with patch.object(legacy,"ROOT",ROOT/"consumer"):
        original = legacy.configure(leaf,owner,support,source,identity,lane)
    cfg = read(original)
    local = cfg["local_refine"]
    local["guided_reference"] = {"manifest":lane["gallery"],"case":lane["case"],
                                "allow_selection":lane["arm"]=="B"}
    if lane["case"] == "artec":
        local["visual"]["neutral_studio"] = True
        registered, = local["expression_repair"]["references"]
        owned_history = pin(ROOT/"fixture/HISTORY_WORLD.npz")
        need(all(registered[field]==owned_history[field] for field in ("sha256","bytes")),
             "The staged existing reference differs from the frozen historical geometry")
        registered["path"] = owned_history["path"]
    config = leaf/"ARMED_GUIDED.json"
    put(config,cfg)
    return config


def gallery_check(ask,session,pick=None):
    raw, body = ask("GALLERY_CATALOG", TOOL, legacy.request("reference_gallery",session))
    need(isinstance(body,dict) and not raw["isError"], "The ordinary App could not list reference pictures")
    rows = body["images"]
    need(len(rows) >= 4 and len({row["image_ref"] for row in rows}) == len(rows)
         and {row["source"] for row in rows} >= {"current","historical"}, "Gallery omitted a physical role")
    overview = [row for row in rows if row["role"] in {"front","oblique"}]
    need({(r["source"],r["role"]) for r in overview} >=
         {("current","front"),("current","oblique"),("historical","front"),("historical","oblique")},
         "The gallery lacks true two-view role coverage")
    for source_name in ("current","historical"):
        picks = [row for row in overview if row["source"] == source_name]
        image_refs = [row["image_ref"] for row in picks]
        framed, reply = ask("APP_PHOTOS_"+source_name.upper(),TOOL,
                            legacy.request("reference_gallery",session,image_refs=image_refs))
        need(not framed["isError"] and isinstance(reply,dict), "Ordinary App could not get a frozen gallery photo")
        media = host.media_parts(framed["content"])
        need([(r["sha256"],list(r["size"])) for r in media] ==
             [(r["sha256"],r["size"]) for r in picks], "Client gallery photos differ from native references")
    if pick:
        local={(pick[k]["source"],pick[k]["role"]) for k in ("target","reference")}-{
            (r["source"],r["role"]) for r in overview}
        if local:
            requested=[row for row in rows if (row["source"],row["role"]) in local]
            raw,_=ask("APP_OPERATOR_SOURCE_DETAILS",TOOL,legacy.request(
                "reference_gallery",session,image_refs=[r["image_ref"] for r in requested]))
            need(not raw["isError"] and [x["sha256"] for x in host.media_parts(raw["content"])]==
                 [x["sha256"] for x in requested],"A selected operator source photo did not arrive")
    return rows


def test_relation(ask,session,rows,pick):
    def at(key):
        marker=pick[key]
        image, = [row for row in rows if (row["source"],row["role"]) == (marker["source"],marker["role"])]
        return {"image_ref":image["image_ref"],"pixel":marker["pixel"]}

    arguments=legacy.request("compare_reference",session,target=at("target"),reference=at("reference"),
                             feature=pick["feature"],preserve=["lower_lid","contralateral_eye","other_skin"])
    body=legacy.successful(ask("APP_PHYSICAL_COMPARISON",TOOL,arguments),"the issued physical comparison")
    need(body["status"] == "reference_compared" and body["transfer"] == pick["transfer"]
         and body["target"] and body["reference"], "Physical comparison differs after normal client transport")
    return body


def check_catalog(tools,lane):
    schema=tools[TOOL]["inputSchema"]["properties"]["op"]
    operations=set(schema.get("enum",[schema.get("const")]))
    needed={"reference_gallery"}
    if lane["case"]=="artec":
        needed.update({"diagnose_coarse_eye","assess_eye_damage","bind","preview","review","view_preview","commit","verify_delivery"})
    else:
        needed.add("measure_same_side_surface")
        need(not operations & relay.WRITE, "Read-only Wind advertised editing operations")
    need(needed <= operations and ("compare_reference" in operations) == (lane["arm"]=="B"),
         "Actual seven-tool catalog did not expose the frozen arm")


def settle_after_turn(leaf, ask, lane, result):
    if lane["case"]=="artec":
        legacy.settle_edit(leaf,ask,lane["session"],result)


def verify_neutral_closeups(links):
    pictures = {row["role"]:row for row in links}
    values = []
    for role in ("closeup_before","closeup_preview"):
        path=Path(pictures[role]["path"])
        need(pin(path)["sha256"]==pictures[role]["sha256"],"Ordinary closeup bytes differ")
        with Image.open(path) as image:
            values.append(np.asarray(image.convert("RGB"),dtype=np.int16))
    left,right=values
    need(left.shape==right.shape and left.shape[:2]==(1440,1440), "Original neutral closeups lost matched optics")
    difference=np.abs(right-left).max(axis=2)
    check={"max_delta":int(difference.max()),"changed_pixels":int((difference>0).sum()),
           "at_least_four":int((difference>=4).sum())}
    need(check["at_least_four"]>0,"The ordinary neutral closeup cannot distinguish the engineering stroke")
    return check


def run_cell(leaf,slot,plan,plan_pin,ready=None):
    start=perf_counter_ns()
    lane=plan["cases"][slot]
    formal=ready is not None
    leaf.mkdir(exist_ok=False)
    result={"status":"failed","slot":slot,"case":lane["case"],"arm":lane["arm"],
            "mode":"edit" if lane["case"]=="artec" else "hold","candidate":plan["product"],"plan":plan_pin,
            "count_actual_turns":0}
    intake=leaf/"OWNED_INPUT.json"
    put(intake,{"cases":{slot:lane}})
    engine=SimpleNamespace(ROOT=ROOT,SESSION=lane["session"],configure=configure)
    operations=set(legacy.EDIT_OPERATIONS if lane["case"]=="artec" else legacy.HOLD_OPERATIONS)
    operations.add("reference_gallery")
    if lane["arm"]=="B":
        operations.add("compare_reference")
    try:
        with patch.object(host,"target",engine), patch.multiple(host,SLOTS={"s01":slot},CAP=relay.CAP), \
             patch.multiple(old,relay=relay,CAP=relay.CAP,WINDOW_NS=WINDOW_NS), \
             patch.object(old.model,"WINDOW_NS",WINDOW_NS), patch.object(relay.counter,"CAP",relay.CAP), \
             host.owned(leaf,"s01",checked(plan["product"]),intake) as (owner,product_root,actual,config,subject):
            before=host.proof(owner,product_root,subject,leaf,"NATIVE_BEFORE_APP")
            result["native_before"]=before
            with old.ordinary(leaf,product_root,actual["product"],config,operations,result) as (ask,app,opened,tools,ledger):
                check_catalog(tools,lane)
                if formal:
                    need(read(checked(opened["catalog"]))==read(checked(ready["opened"]["catalog"])),
                         "Actual model catalog differs from zero-model App")
                    turn=old.turn_once(leaf,app,opened,tools,ledger,owner,plan)
                    result.update(turn_status=turn["status"],turn=pin(leaf/"turn_1/TURN.json"))
                    settle_after_turn(leaf,ask,lane,result)
                else:
                    pick=read(checked(plan["operator_picks"]))[lane["case"]] if lane["arm"]=="B" else None
                    rows=gallery_check(ask,lane["session"],pick)
                    result["gallery"]=[{k:row[k] for k in ("source","role","size","sha256")} for row in rows]
                    if pick:
                        result["comparison"]=test_relation(ask,lane["session"],rows,pick)
                    if lane["case"]=="artec":
                        def start_routed(tag,tool,arguments):
                            if pick and tag=="FIND_ACTUAL_SCOPE":
                                return legacy.follow(ask,tag,result["comparison"]["next_actions"]["locate"])
                            return ask(tag,tool,arguments)
                        result["preflight"]=legacy.edit_preflight(leaf,start_routed,lane["session"],"moderate")
                        result["neutral_closeup"]=verify_neutral_closeups(result["preflight"]["images"])
                    else:
                        result["preflight"]=legacy.read_preflight(leaf,ask,lane["session"])
            after=host.proof(owner,product_root,subject,leaf,"NATIVE_AFTER_APP")
            result["native_after"]=after
            if not (result.get("model_saved") or (not formal and lane["case"]=="artec")):
                need(before==after and not list((leaf/"delivery").glob("*.blend")),
                     "Unselected or read-only case changed native geometry or saved an output")
        result["status"]="formal_slot_completed" if formal else "preflight_pass"
    except Exception:
        result["failure"]=traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"]=old.model_submissions(leaf,plan if formal else None)
        except Exception:
            result["submission_audit_failed"]=traceback.format_exc()
        result["wall_ns"]=perf_counter_ns()-start
        put(leaf/"RESULT.json",result)
        print(slot,result["status"],result.get("failure",""),flush=True)
    return result


def run(args):
    formal=args.phase=="formal"
    if formal:
        need(args.approve and args.preflight, "Exact zero-model preflight plus one formal authorization required")
        prelim=read(args.preflight)
        plan=read(checked(prelim["plan"]))
        rows={k:read(checked(v)) for k,v in prelim["slots"].items()}
        need(prelim["status"]=="preflight_pass" and set(rows)==set(ORDER)
             and all(row["count_actual_turns"]==0 and row["status"]=="preflight_pass" for row in rows.values())
             and tuple(plan["order"])==ORDER and plan["prompt"]==PROMPT and
             plan["engineering"]==pin(checked(plan["engineering"])), "The ordinary physical preflight has not passed")
        claim=ROOT/"consumer/FORMAL_CLAIM.json"
        put(claim,{"preflight":pin(args.preflight),"plan":prelim["plan"],"formal_order":list(ORDER)})
    else:
        plan=make_plan(args)
        rows={}
    out=ROOT/"consumer"/args.generation
    out.mkdir(parents=True,exist_ok=False)
    plan_pin=put(out/"PLAN.json",plan)
    outputs={}
    expected="formal_slot_completed" if formal else "preflight_pass"
    for slot in ORDER:
        path=out/slot
        result=run_cell(path,slot,plan,plan_pin,rows.get(slot))
        outputs[slot]=pin(path/"RESULT.json")
        # An ordinary business failure does not replace a consumed slot.
        if result.get("app_close",{}).get("forced") or result.get("app_close",{}).get("pids"):
            break
        owner_exit=path/"OWNER_EXIT.json"
        if owner_exit.exists() and read(owner_exit).get("status")!="pass":
            break
    all_done=len(outputs)==len(ORDER) and all(read(checked(r))["status"]==expected for r in outputs.values())
    if all_done and not formal:
        tested={name:read(checked(r)) for name,r in outputs.items()}
        need(all(tested[asset+"_A"]["gallery"]==tested[asset+"_B"]["gallery"] for asset in ("artec","wind")),
             "The actual client gallery bytes differed across the pair")
    put(out/"SUMMARY.json",{"status":expected if all_done else "partial_or_failed","slots":outputs,
                             "unlaunched":[slot for slot in ORDER if slot not in outputs],"plan":plan_pin,
                             "actual_turns":sum(read(checked(x))["count_actual_turns"] for x in outputs.values())})
    return all_done


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("preflight","formal"))
    parser.add_argument("generation")
    for field in ("product","artec-gallery","wind-gallery","engineering","operator-picks","preflight"):
        parser.add_argument("--"+field,type=Path)
    parser.add_argument("--artec-recipe",type=Path,default=ARCHIVE/"p/c02/continuous/ARMED.json")
    parser.add_argument("--wind-recipe",type=Path,default=ARCHIVE/"consumer/WIND_ARM_TEMPLATE.json")
    parser.add_argument("--approve",action="store_true")
    raise SystemExit(0 if run(parser.parse_args()) else 1)
