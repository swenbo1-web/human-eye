"""Read-only, declared-reference integration controls. No edits or external model replies."""
from dataclasses import asdict
from io import BytesIO
import json
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
FIX = HERE.parent/"m4_m6_current_point_113"
sys.path.insert(0,str(FIX))
from kit_acceptance import checked, check_kit, need, pin, put, templates, MEASURE


# The operator specifies the target and, independently, any scope.
CASES = {"locate":"near","toward":"near","away":"far","relocated":"other",
         "limited":"near","bad_digest":"near","skip":"same"}
BOX = [144,144,496,496]


def read(path):
    return json.loads(path.read_bytes())


def open_pin(p):
    return json.loads(checked(p))


def assigned_limits(current, old, designation, condition):
    """Artificial operator limits for these generated surfaces only."""
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.reference_snapshot import digest
    if condition=="locate":
        return None
    with np.load(BytesIO(checked(current["native"])),allow_pickle=False) as arrays:
        vertices = arrays["world"]
    # Keep the outer ring fixed, independently of which line is selected.
    d = np.max(np.abs(vertices[:,:2]),axis=1)
    movable=(d<.023)
    if condition=="limited":
        movable &= vertices[:,0] > 0.
    scope=Scope(pair_sha256=designation["intent"].provenance,
                current_sha256=current["source"]["sha256"], historical_sha256=old["source"]["sha256"],
                region=tuple(BOX),licensed=tuple(np.flatnonzero(movable).tolist()),
                held=tuple(np.flatnonzero(d>.04).tolist()),radius_mm=14.,
                peak_mm=.4,total_mm=10.,repeat_mm=.021,extent="inside_box")
    return dict(designation,scope=scope,scope_sha256="0"*64 if condition=="bad_digest"
                else digest(asdict(scope)))


def check_pages(view):
    pages=dict(summary=view.summary(),**{k:view.detail(k) for k in ("reference","stations","limits")})
    need(all(r["read_only"] and r["health"]=="unknown" and
             r["trial_authorized"] is r["geometry_edit_authorized"] is False and r["writes"]==0
             for r in pages.values()),"authority")
    return pages


def run(root, name, kit_sha, cases_sha, pairs_sha):
    started=time.perf_counter()
    base=root/"scope"
    assets=pin(base/"inputs/CASES.json")
    paired_cases=pin(base/"DESIGNATIONS.json")
    need((assets["sha256"],paired_cases["sha256"])==(cases_sha,pairs_sha),"wrong_inputs")
    files=open_pin(assets)
    reference=CASES[name]
    entry=open_pin(paired_cases)[reference]
    cur=files["current"]
    source=open_pin(cur["source"])
    old=open_pin(files[reference]["source"])
    kit=root/"package/kit"
    meta,_,_=check_kit(kit,kit_sha)
    installation=read(root/"package/INSTALL_PIN.json")
    installed=open_pin(installation)
    site=Path(installed["installation"]).resolve(strict=True)
    need(installed["kit_sha256"]==kit_sha and meta["source_sha256"]==installed["source_sha256"],
         "different_install")
    sys.path[:0]=[str(kit),str(site)]
    import owner_session, commission_current
    from joint_acceptance import blender
    from human_eye_plugin import prepared_review
    from human_eye_plugin.surface_reference import ReferenceIntent
    need(Path(prepared_review.__file__).resolve().parents[1]==site and
         Path(owner_session.__file__).resolve().parent==kit,"wrong_import")
    out=base/name
    out.mkdir()
    binding=commission_current.commission(out/"registration", source, capture=cur["capture"],
        closed=cur["closed"],installation=installation,focus_policy="assisted_grid",region_xyxy_px=BOX)
    designation=dict(registration=entry["registration"],intent=ReferenceIntent(
        entry["provenance"],entry["semantic_target"],"same_index_from_owned_copy"))
    limits=assigned_limits(source, old, designation, name)
    put(out/"LIMITS.json",None if limits is None else
        dict(scope=asdict(limits["scope"]),scope_sha256=limits["scope_sha256"]))
    task=dict(binding_pin=binding,region_xyxy_px=BOX,designated=designation,
              intent="Find the largest axial difference within the registered comparison box.")
    prepared=prepared_review.prepare_review(owner_session=owner_session,
        strategy="largest_registered_change",**task)
    receipt=prepared.receipt()
    put(out/"DECIDED.json",receipt)
    session="owner-profile"
    work=out/"workspace"
    copy=owner_session.stage_workspace(binding,work)
    settings=owner_session._configuration(work,source,installed,BOX,12345,session)
    spec=dict(session_id=session,registration={},output_root=str(work/"delivery"),
              armed_input=copy["path"],expected_input_sha256=copy["sha256"],op=MEASURE,
              current_reference=settings["local_refine"]["current_reference"])
    fixture=pin(FIX/"joint_fixture.py")
    put(out/"PLAN.json",dict(current=copy,owner=binding,spec=spec,fixture=fixture,
        launcher=pin(Path(__file__)),example=pin(kit/"joint.py"),entrypoint=pin(kit/"owner_session.py"),
        templates=templates(site,out,copy,spec),limits=pin(out/"LIMITS.json"),
        designation=entry,decision=pin(out/"DECIDED.json")))
    with blender(out,open_pin(cur["closed"])["binary"],fixture) as port:
        start=time.perf_counter()
        view=prepared.review_brief(**task,workspace=work,host_port=port,session_id=session,paired=limits)
        elapsed=time.perf_counter()-start
        public=check_pages(view)
        put(out/"PAGES.json",public)
    checked(copy)
    result=read(work/"REGION.json")
    n=result["calls"]["m6"]
    before,after,close=(read(out/(s+".json")) for s in ("BEFORE","AFTER","BLENDER_CLOSED"))
    need(close["exit_code"]==0 and not close["forced"] and close["pid"]==before["pid"] and
         after==dict(before,requests=4 if not n else 5+n) and
         n==(0 if receipt["choice"]=="skip" else 10) and result["calls"]["m4"]==2,
         "close_or_count")
    need(check_pages(view)==public and result["numbers"]["current"]==public["stations"]["current"] and
         not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()) and
         result["writes"]==0 and not result["geometry_edit_authorized"],"unexpected_output")
    put(out/"RESULT.json",dict(mode="profile",calls=[2,n],host_calls=after["requests"],writes=0,
        response=pin(work/"PROFILE.json"),closed=close,review_seconds=elapsed,
        seconds=time.perf_counter()-started,expect_empty=n==0,owner_region=pin(work/"REGION.json")))
    print(name,receipt["choice"],result["calls"],public["summary"].get("reference"),
          public["summary"].get("estimate"))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==6,"isolated_python")
    run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:])
