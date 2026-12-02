"""Exercise independent no-reference and historical reads through the supported tool."""
from __future__ import annotations

from pathlib import Path
import traceback
from unittest.mock import patch

import run036 as run
import history033

ROOT=run.ROOT
old=run.old
read,put,pin,checked,need=run.read,run.put,run.pin,run.checked,run.need
LIVE=run.live
WIND=ROOT.with_name("M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024")/"wind_assets_001/PLAN.json"
HISTORY=ROOT.with_name("M6-PLUGIN-REFINE-POINT-VISIBILITY-033")/"history_001/prep_face/RESULT.json"


def wind(leaf, source):
    plan=read(WIND)
    row={k:plan[k] for k in ("asset","registration","visual")}
    row.update(session=run.SESSION,id="wind-036",goal="lift_dent")
    reg=read(checked(plan["registration"]))
    for name in ("asset","visual"):
        checked(row[name])
    gui=old.BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:"fengchi_036_no_authorized_reference"}
    support=gui.prepare()
    began=old.now()
    owner=None
    outcome={"status":"failed","fixture":pin(WIND)}
    try:
        owner=old.STD.boot(leaf,row,source,support,gui)
        old.REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        native=old.BASE.probe(owner,leaf,"SOURCE_NATIVE",reg["object_name"])
        config=old.previous.OLD.config(leaf,owner,row,source,support)
        need(not read(config)["local_refine"].get("measurement"),"No-reference case gained a reference")
        with old.REPAIR.r1.client(leaf/"ordinary",config,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            observed=old.BASE.observe(client,reg)
            scope=LIVE.ok(old.ask(client,leaf,"BOUND","bind",**{
                **old.BASE.scope_request(observed,reg),"goal":"lift_dent"}),"bound")
            trial=LIVE.ok(old.ask(client,leaf,"ACTUAL_DRAFT","preview",scope_ref=scope["scope_ref"],
                    edit="lift_dent",direction="surface_outward",strength="light"),"previewed")
            args={"scope_ref":scope["scope_ref"],"preview_ref":trial["preview_ref"]}
            measure=LIVE.ok(old.ask(client,leaf,"NO_REFERENCE_MEASURE","measure",**args),"target_depth_unknown")
            review=LIVE.ok(old.ask(client,leaf,"DRAFT_PROTECTION","review",preview_ref=trial["preview_ref"]),"reviewed")
            need(measure["target_depth_mm"] is None and review["evaluated_geometry_sha256"]==trial["evaluated_geometry_sha256"]
                 and not measure.get("remaining_reach") and not review.get("remaining_reach"),
                 "Fengchi uncontrolled target received measured or inferred reach")
            need(trial["affected_control_vertices"]>0 and review["checks"]["outside_support_changes"]==0
                 and not any(review["checks"]["hard_position_changes"].values()),"Actual authorized motion was unproven")
            LIVE.ok(old.ask(client,leaf,"RESTORED","revert",preview_ref=trial["preview_ref"]),"reverted")
        need(old.BASE.probe(owner,leaf,"SOURCE_NATIVE_AFTER",reg["object_name"])==native,"No-reference revert changed source")
        LIVE.last.proof_no_write(leaf)
        outcome.update(status="verified_no_authorized_reference",movement=trial["affected_control_vertices"],
                       measure=pin(leaf/"NO_REFERENCE_MEASURE.json"),review=pin(leaf/"DRAFT_PROTECTION.json"))
    except Exception:
        outcome["error"]=traceback.format_exc()
        print(outcome["error"],flush=True)
    finally:
        if owner is not None:
            outcome["owned_close"]=old.REPAIR.r1.closed_owner(owner)
        leaf.mkdir(exist_ok=True,parents=True)
        outcome["wall_ns"]=old.now()-began
        put(leaf/"RESULT.json",outcome)


def historical(leaf):
    history033.ROOT=ROOT
    with patch.object(old.stock,"select",lambda arm,candidate="candidate":old.select("candidate_compact")):
        history033.ordinary(HISTORY,leaf,"B",candidate="candidate")


def main():
    run.configure()
    directory=ROOT/"secondary"/"ordinary_001"
    directory.mkdir(parents=True,exist_ok=False)
    source=old.select("candidate_compact").product()
    historical(directory/"historical")
    wind(directory/"fengchi",source)
    put(directory/"RESULT.json",{k:pin(directory/k/"RESULT.json") for k in ("historical","fengchi")})


if __name__=="__main__":
    main()
