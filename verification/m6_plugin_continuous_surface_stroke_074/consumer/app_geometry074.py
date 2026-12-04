"""Use the already-qualified continuous-total stroke in one ordinary App case."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import app074 as app
import relay_geometry074 as relay

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run074 as geometry


ROOT=app.ROOT/"geometry"
STAGE=ROOT/"input"
METHOD="continuous_total"
SESSION=relay.SESSION
TOOL=relay.TOOL
PROMPT=("请看这份笑脸研究副本，画面左侧眼下有一小片皮肤不顺。"
        "请先确认是哪一层和是否确实有凹陷。证据支持时，在现有许可内把这小片向外提一点，"
        "让它顺着周围曲面接回去，保留下眼睑、原表情和其他皮肤。允许试一笔和撤回。"
        "请实际比较同稿的高清局部修前修后、斜侧和整脸，说明中心、边缘和受保护的部分。"
        "如果决定保留，可以另存并核实研究副本能重开，把可打开的图和文件给我。若不合适就撤回。")
need,pin,read,put=app.need,app.pin,app.read,app.put


def checked_setup(leaf, owner, support, source, identity, lane):
    path=Path(lane["public"]["path"])
    need(pin(path)==lane["public"], "Geometry public input changed")
    return geometry.setup_face(leaf,owner,support,source,identity,read(path),METHOD,"missing")


def frozen():
    file=ROOT/"FORMAL_PLAN.json"
    expected={"prompt":PROMPT,"model":app.model.MODEL,"reasoning":app.model.EFFORT,"method":METHOD,
              "max_business_calls":12,"max_turn_ns":300_000_000_000,"max_turns":1}
    if not file.exists():
        put(file,expected)
    need(read(file)==expected and app.host.CAP==12 and app.model.WINDOW_NS==expected["max_turn_ns"],
         "Continuous geometry formal task changed")
    return pin(file)


def op(name, **kwargs):
    return {"op":name,"session_id":SESSION,**kwargs}


def follow(ask, label, command):
    return ask(label,command.get("tool",TOOL),command.get("arguments",command))


def candidate_preflight(leaf,ask):
    _, entry=ask("GEO_IDENTIFY",TOOL,op("diagnose_coarse_eye",pictures="overview"))
    need(entry["status"]=="source_identified","Native rough observation did not register the geometry layer")
    action=entry["next_read"]
    _, obs=follow(ask,"GEO_READ_NATIVE",action)
    _, bound=follow(ask,"GEO_BIND",obs["next_actions"]["bind_reconstruct_eye"])
    scope=bound["scope_ref"]
    _, facts=ask("GEO_MEASURE",TOOL,op("assess_eye_damage",scope_ref=scope,strength="moderate"))
    need(bound["status"]=="bound" and facts["writes"]==0,"Native geometry scope or evidence not established")
    _, draft=ask("GEO_PREVIEW",TOOL,op("preview",scope_ref=scope,edit="reconstruct_eye",strength="moderate"))
    ref=draft["preview_ref"]
    need(draft["status"]=="previewed","Actual ordinary geometry preview missing")
    _, unshown=ask("GEO_REVIEW_WITHOUT_IMAGES",TOOL,op("review",preview_ref=ref))
    need("save_if_selected" not in unshown["next_actions"],"Geometry has a user-facing save before producing selected pictures")
    raw,_=ask("GEO_FOREIGN_PREVIEW",TOOL,op("view_preview",preview_ref="local-refine-preview:foreign",view_set="decision"),accepted=False)
    need(not any(row.get("type")=="image" for row in raw["content"]),"Foreign geometry receipt exposed a current picture")
    raw, pictures=follow(ask,"FIRST_FULL_DECISION_IMAGES",draft["next_actions"]["view_decision"])
    app.compare_bytes(raw,pictures)
    originals=app.open_originals(pictures,(leaf/"delivery").resolve())
    need(pictures["preview_ref"]==ref and "decision_evidence" in pictures, "Geometry photos lack exact preview or measurement")
    _, reviewed=follow(ask,"GEO_REVIEW_AFTER_PHOTOS",pictures["next_actions"]["review"])
    need(reviewed["preview_ref"]==ref and reviewed["checks"]["status"]=="pass","Geometry native review did not check the pictured draft")
    _, saved=follow(ask,"GEO_SAVE",reviewed["next_actions"]["save_if_selected"])
    _, verified=ask("GEO_VERIFY",TOOL,op("verify_delivery",operation_id=saved["operation_id"]))
    need(saved["status"]=="saved" and verified["verified"] and not verified["verification_cache_hit"]
         and verified["save_receipt"]["preview_ref"]==ref and verified["saved_file"]["sha256"]==saved["saved_sha256"],
         "Geometry App deliverable did not verify independently")
    return {"selected_preview":ref,"review":reviewed,"decision_paths":originals,"verification":verified}


def settle(leaf,ask,result):
    rows=[(req["arguments"].get("op"),body) for req,body,_ in app.previous.exchanges(leaf)
          if req["name"]==TOOL and isinstance(body,dict)]
    saves=[body for op,body in rows if op=="commit" and body.get("status")=="saved"]
    need(len(saves)<=1,"More than one model geometry save")
    reverted=[body for op,body in rows if op=="revert" and body.get("status")=="reverted"]
    previews=[body["preview_ref"] for op,body in rows if op=="preview" and body.get("status")=="previewed"]
    need(len(previews)<=1 and len(reverted)<=1,"More than one model geometry trial")
    if reverted:
        result["model_explicit_revert"]=reverted[0]
    if saves:
        saved,=saves
        path=Path(saved["path"]).resolve(strict=True)
        need(path.is_relative_to((leaf/"delivery").resolve()) and pin(path)["sha256"]==saved["saved_sha256"],
             "Wrong model selected geometry file")
        _, verified=ask("POST_COLD_VERIFY_MODEL_SELECTION",TOOL,op("verify_delivery",operation_id=saved["operation_id"]))
        result.update(model_saved=pin(path),model_saved_receipt=saved,model_selection_reopen=verified)
    elif previews and not reverted:
        _, status=ask("POST_RETIRE_UNSELECTED",TOOL,op("revert",preview_ref=previews[0]))
        need(status["status"]=="reverted","Unselected model geometry trial not retired")
        result["unselected_model_trial_withdrawn_by_operator"]=True


def inputs(score,reopen):
    cold=read(reopen)["first"]
    proof=cold["verification"]["readback"]["checks"]
    need(read(score)["geometry_only_gate_074"] and cold["verified"] and not cold["verification_cache_hit"]
         and all(proof[name] for name in ("independent_blender_process","same_selected_evaluated_mesh",
                                        "zero_weight_exact_original","restored_weight_exact_candidate")),
         "No physically qualified continuous-total result and reopen")
    path=geometry.old.FIXTURE/"CURRENT.json"
    public=read(path)
    leaf=STAGE/"intake_001/INPUTS.json"
    expected={"cases":{"face":{"asset":public["asset"],"registration":{"object_name":public["object_name"]},"public":pin(path)}},
              "engineering_proofs":{"score":pin(score),"independent_reopen":pin(reopen)}}
    if not leaf.exists():
        leaf.parent.mkdir(parents=True,exist_ok=False)
        put(leaf,expected)
    need(read(leaf)==expected,"Geometry source or engineering proof changed")


def run(args):
    inputs(args.score,args.reopen)
    lane=SimpleNamespace(ROOT=STAGE,configure=checked_setup)
    native_probe=geometry.old.inherited.base.probe
    def proof(owner,source,subject,leaf,label):
        return native_probe(owner,leaf,label,subject)

    def catalogue(properties,phase):
        operations=set(properties["op"]["enum"])
        return relay.OPERATIONS <= operations and "decision" in properties["view_set"]["enum"]

    with patch.multiple(app,ROOT=ROOT,SESSION=SESSION,staging=lane,relay=relay,PROMPT=PROMPT,
                        frozen=frozen,candidate_preflight=candidate_preflight,settle_actual=settle,catalogue=catalogue), \
         patch.object(app.host,"proof",proof):
        return app.run(args)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal"))
    cli.add_argument("generation")
    cli.add_argument("product",type=Path)
    cli.add_argument("--score",required=True,type=Path)
    cli.add_argument("--reopen",required=True,type=Path)
    cli.add_argument("--preflight",type=Path)
    cli.add_argument("--legacy",type=Path)
    cli.add_argument("--confirm-frozen",action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
