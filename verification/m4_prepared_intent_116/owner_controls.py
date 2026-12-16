"""Probe the relocated operator with the development receipts. Zero live hosts."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile


def read(file):
    return json.loads(file.read_bytes())


def controls(root):
    kit, dev = root/"package", root/"dev"
    spec = read(kit/"installed/INSTALL.json")
    site = Path(spec["installation"])
    sys.path[:0] = [str(kit/"kit"), str(site)]
    import owner_session
    from reader import need, check, put
    from human_eye_plugin import prepared_review
    from human_eye_plugin.surface_reference import ReferenceIntent

    need(Path(prepared_review.__file__).resolve().parents[1]==site and
         Path(owner_session.__file__).resolve().parent==kit/"kit", "wrong_import")
    def designation(row):
        return dict(registration=row["registration"],
                    intent=ReferenceIntent(row["provenance"],row["semantic_target"],
                                           "same_index_from_owned_copy"))

    def plan(key):
        return read(dev/key/"cold/PLAN.json")["owner"]
    a=plan("designated-P02")
    b=plan("skip-P02")
    def src(binding):
        return json.loads(check(json.loads(check(binding))["registration"]))["current"]
    need(src(a)==src(b) and a!=b,"controls_do_not_share_frozen_photo")
    refs=read(dev/"DESIGNATIONS.json")
    neutral=designation(refs["P02"])
    other=designation(read(dev/"DIFFERENT.json"))
    target=dict(binding_pin=a, region_xyxy_px=[144,144,496,496],
                intent="inspect largest absolute difference",designated=neutral)
    def prepare(**kw):
        params=dict(target,**kw)
        return prepared_review.prepare_review(owner_session=owner_session, **params,
                                                 strategy="largest_registered_change")
    base=prepare()
    changed=prepare(designated=other)
    a0=base.receipt()
    b0=changed.receipt()
    need(a0["photo_sha256"]==b0["photo_sha256"] and
         a0["choice"]=="skip" and b0["choice"]!="skip","history_not_bound")
    results=[]
    def require_refusal(kind, expected, attempt):
        try:
            attempt()
        except ValueError as exc:
            need(str(exc)==expected, "different_refusal_" + kind + "_" + str(exc))
            results.append([kind,str(exc)])
        else:
            raise ValueError("not_refused_"+kind)
    with tempfile.TemporaryDirectory(dir=root) as workspace:
        def redeem(p,**kw):
            return p.review_brief(workspace=workspace,host_port=0,**dict(target,**kw))
        for change,kw in [("different_binding_same_current",dict(binding_pin=b)),
                          ("different_designation",dict(designated=other)),
                          ("removed_designation",dict(designated=None)),
                          ("intent_changed",dict(intent=target["intent"]+" elsewhere")),
                          ("box_changed",dict(region_xyxy_px=[145,144,496,496]))]:
            item=prepare()
            require_refusal(change,"different_prepared_target",lambda:redeem(item,**kw))
            require_refusal("reuse_after_"+change,"prepared_intent_spent",lambda:redeem(item))
        require_refusal("other_estimate","different_estimate_target",
                        lambda:redeem(base,paired=dict(other,scope=None,scope_sha256="0"*64)))
        require_refusal("different_mesh","different_registered_current",
                        lambda:prepare(designated=designation(refs["P01"])))
        mismatch=deepcopy(neutral)
        mismatch["registration"]["sha256"]="0"*64
        require_refusal("changed_reference_hash","registration_mismatch",
                        lambda:prepare(designated=mismatch))
        require_refusal("no_reference","explicit_strategy_required",
                        lambda:prepare(designated=None))
        require_refusal("out_of_bounds","bad_half_open_box",
                        lambda:prepare(region_xyxy_px=[144,144,1000,496]))
        need(not list(Path(workspace).iterdir()),"unexpected_dispatch")
    return dict(same_current_photo=True, neutral=a0["choice"], changed_reference=b0["choice"],
                first_queries=a0["comparison"]["rays"],second_queries=b0["comparison"]["rays"],
                negative_controls=results,live_calls=0,edits=0)


if __name__=="__main__":
    assert sys.flags.isolated and sys.dont_write_bytecode
    root=Path(sys.argv[1]).resolve(strict=True)
    out=controls(root)
    with (root/"CONTROLS.json").open("x",encoding="ascii") as f:
        json.dump(out,f,sort_keys=True)
    print(json.dumps(out))
