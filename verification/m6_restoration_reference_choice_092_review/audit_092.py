"""Hash check of originals, independent model traffic inspection and native review driver."""
import argparse
import base64
from collections import Counter
from io import BytesIO
import hashlib
import json
from pathlib import Path
import re
import subprocess
from PIL import Image
import audit_geometry as geometry

HERE=Path(__file__).resolve().parent
R=geometry.R
IMPL="08d05e1091cd58535fff7b90552c27cfb056e85f"
A="aaa07d3dc734b15d62c7b54e36535ebbd838224f"
B="5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
DIR="verification/m6_plugin_restoration_reference_choice_092"
MANIFEST="239f204cc9b952d5a07f375db0c1d4fe9f0904bd1eb172ef6fa810c9cbe349f7"
J=geometry.J
H=lambda b:hashlib.sha256(b).hexdigest()
git=lambda *args:subprocess.check_output(["git",*args],cwd=HERE.parent.parent)


def verified(row):
    p=Path(row["path"]) if "path" in row else R/row["relative"]
    assert p.stat().st_size==row["bytes"] and H(p.read_bytes())==row["sha256"],p
    return p


def custody():
    evidence=json.loads(git("show",IMPL+":"+DIR+"/EVIDENCE.json"))
    assert git("rev-parse",IMPL+"^").decode().strip()==B
    actual_change=git("diff","--name-only",A,B,"--","human_eye_plugin").decode().splitlines()
    assert sorted(actual_change)==["human_eye_plugin/local_refine_guided_reference.py","human_eye_plugin/local_refine_guided_reference_native.py"]
    for row in evidence["source_files"]:
        assert H(git("show",IMPL+":"+DIR+"/"+row["relative"]))==row["sha256"]
    for row in evidence["primary_evidence"].values():
        verified(row)
    invpath=verified(evidence["inventory"])
    assert H(invpath.read_bytes())==MANIFEST
    inv=J(invpath)
    listed=set()
    for row in inv["files"]:
        p=verified(row).resolve()
        assert p.is_relative_to(R.resolve()) and p==(R/row["relative"]).resolve() and p not in listed
        listed.add(p)
    assert listed=={p.resolve() for p in R.rglob("*") if p.is_file() and p!=invpath}
    assert len(listed)==inv["entries"]==1752
    assert sum(row["bytes"] for row in inv["files"])==inv["file_bytes"]==756873929
    clean=J(R/"cleanup_092_receipts/CLEANUP_RESULT.json")
    deleted={}
    for raw in (R/"cleanup_092_receipts/ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        row=json.loads(raw);f=row["file"];p=(R/f["relative"]).resolve()
        assert p.is_relative_to(R.resolve()) and p not in listed and not p.exists() and p not in deleted
        deleted[p]=f["bytes"]
        if row["basis"]=="byte_identical_to_retained_source":
            assert row["recovery"]["sha256"]==f["sha256"]; verified(row["recovery"])
    c=clean["counts"]
    assert len(deleted)==c["removed_files"]==c["before"]["files"]-c["after"]["files"]
    assert sum(deleted.values())==c["removed_bytes"]==c["before"]["bytes"]-c["after"]["bytes"]
    assert not clean["final_process_check"]["processes"] and not clean["final_process_check"]["listeners"]
    counts={}
    for group in ("reopened","reopened_shared_read_only_links"):
        cc=Counter()
        for row in clean[group]:
            p=verified(row["receipt"]);assert p.resolve()==Path(row["path"]).resolve()
            if p.suffix.lower()==".png":
                with Image.open(p) as im: im.load()
            cc[p.suffix.lower()]+=1
        counts[group]=dict(cc)
    return dict(baseline=A,candidate=B,implementation=IMPL,inventory=MANIFEST,files=len(listed),
                bytes=inv["file_bytes"],deleted_files=len(deleted),deleted_logical_bytes=sum(deleted.values()),
                checked_reopen_receipts=counts,processes_or_listeners_at_close=0,changed_product_files=actual_change)


def frames(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:yield json.loads(line)


def media(parts):
    out=[]
    for item in parts:
        if item.get("type")!="input_image":continue
        data=base64.b64decode(item["image_url"].split(",",1)[1],validate=True)
        with Image.open(BytesIO(data)) as im:
            im.load(); assert im.format=="PNG"
            out.append({"sha256":H(data),"width":im.width,"height":im.height})
    return out


def formal(tag):
    p=R/"consumer/formal_001"/tag
    audit=J(p.parent/"AUDITED.json")["slots"][tag]
    calls=[]
    for f in (p/"service_wire").rglob("IN.jsonl"):
        results={v.get("id"):v for v in frames(f.with_name("OUT.jsonl")) if "result" in v or "error" in v}
        for row in frames(f):
            if row.get("method")=="tools/call":
                args=row["params"];rep=results[row["id"]];body=rep.get("result",{})
                calls.append(dict(tool=args["name"],op=args.get("arguments",{}).get("op"),error=bool(rep.get("error") or body.get("isError"))))
    attachments=[];tool_images=[];final=[];finished=[];usage={}
    for frame in frames(p/"app_protocol/RX.jsonl"):
        params=frame.get("params",{});it=params.get("item",{});m=frame.get("method")
        if m=="rawResponseItem/completed" and it.get("type")=="message" and it.get("role")=="user":
            attachments.extend(media(it["content"]))
        if m=="rawResponseItem/completed" and it.get("type")=="custom_tool_call_output":
            tool_images.extend(media(it["output"]))
        if m=="item/completed" and it.get("type")=="agentMessage":
            final.append(it["text"])
        if m=="turn/completed":finished.append(params["turn"].get("status"))
        if m=="thread/tokenUsage/updated":usage=params["tokenUsage"]["total"]
    archived=(p/"turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    assert len(finished)==1 and finished[0]=="completed" and final[-1].strip()==archived
    att=J(p/"ACTUAL_MODEL_USER_IMAGES.json")["attachments"]
    assert [H(verified(row).read_bytes()) for row in att]==[v["sha256"] for v in attachments]
    assert [(x["width"],x["height"]) for x in attachments]==[(1440,1440)]*2
    links=re.findall(r"\]\((/?[A-Za-z]:/[^)]+\.png)\)",archived)
    for target in links:
        f=Path(target.lstrip("/"))
        assert f.resolve().is_relative_to((p/"delivery").resolve())
        assert H(f.read_bytes()) in {v["sha256"] for v in tool_images}
        with Image.open(f) as im:im.load()
    def signature(phase):
        r=J(p/("NATIVE_"+phase+"_APP.json"))
        return json.loads(r["response"]["result"]["result"].strip().split("SIGNATURE=")[1])
    render_files=[f.relative_to(p/"delivery") for f in (p/"delivery").rglob("*.blend")]
    assert signature("BEFORE")==signature("AFTER")
    assert all(f.parts[0]==".local_refine_views" and f.name=="render_snapshot.blend" for f in render_files)
    assert len(calls)==audit["actual_calls"] and all(c["op"] in ("assess_surface_target","reference_gallery","compare_reference","observe") for c in calls), calls
    assert len(tool_images)==(2 if tag=="s02" else 4)
    assert len(links)==(2 if tag=="s02" else 0)
    assert not audit["ordinary_attempted_preview_protocol"] and not audit["actual_decision_tools"]
    positive=J(R/"consumer/FORMAL_092.json")["positive"]
    assert positive=="unsubmitted_quality_threshold_not_met" and not (p.parent/"s01").exists()
    return dict(question_count=1,read_only_configuration=True,observed_calls=calls,initial_images=attachments,
        tool_images=tool_images,final_links=links,final_sha256=H(archived.encode()),
        input_tokens=usage["inputTokens"],cached_input_tokens=usage["cachedInputTokens"],output_tokens=usage["outputTokens"],
        independent_zero_state_change=True,attempted_previews=0,saved_files=0,
        private_render_snapshots=[f.as_posix() for f in render_files])


def ordinary():
    er=J(R/"ENGINEERING_LEE_092.json")
    stderr=verified(er["A_original_neutral_scope_refusal"]["ordinary_stderr"]).read_text(encoding="utf-8")
    assert "guided_reference_private_manifest_required" in stderr
    bases=[R/"engineering"/arm/"same_side" for arm in ("a_native","b_native")]
    cw=J(R/"engineering/calibration_003/B_wind/ORDINARY_CHANGED.json")["value"]
    assert cw["repair_direction"]["status"]=="unknown" and not cw["geometry_edit_authorized"]
    coverage=cw["target"]["coverage"]
    assert coverage["attempted"]==81 and coverage["paired_same_material_location"]==0
    wind=J(R/"ordinary/wind_calibration_002/base/RESULT.json")["business"]["opposite_eye"]["query"]
    side=wind["body"]["opposite_eye_comparison"]
    assert side["patch"]["valid"]==251 and side["patch"]["total"]==377 and wind["body"]["writes"]==0
    for b in bases:
        read=J(b/"ACTUAL_EXACT_REGISTERED_POINTS.json")["value"]
        stop=J(b/"ACTUAL_CHEEKWARD_REGISTRATION.json")["value"]
        keep=J(b/"ACTUAL_RETAIN_AND_VERIFY.json")["value"]
        assert read["transfer"]=="supported" and not read["geometry_edit_authorized"] and read["writes"]==0
        assert stop["transfer"]=="unknown" and stop["reason"]=="cheekward_far_recovery_requires_unverified_transition"
        assert keep["saved"] and keep["verified"]
    checks=J(bases[-1]/"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION.json")["value"]["checks"]
    assert not any(checks["hard_position_changes"].values()) and checks["outside_support_changes"]==0
    assert checks["contact_and_face_orientation"]["status"]=="pass"
    assert er["revert"]["exact_original_restored"] and J(verified(er["revert"]["result"]))["exact_original_restored"]
    return dict(confirmed_compatibility=True,write_from_comparison=False,
                ordinary_horizontal="supported",ordinary_cheekward=stop["reason"],
                evaluation_normal_changes_at_fixed_coordinates=checks["unchanged_position_changed_corner_normals"],
                max_evaluated_normal_change_on_fixed_corners_deg=checks["max_evaluated_normal_delta_deg_on_fixed_positions"],
                ordinary_contact_status=checks["contact_and_face_orientation"]["status"],
                engineering_revert_confirmed=True,wind_cross_version=cw["repair_direction"]["status"],
                wind_pairs=[coverage["paired_same_material_location"],coverage["attempted"]],
                same_draft_wind_coverage=[side["patch"]["valid"],side["patch"]["total"]],
                same_draft_wind_line_excess_sag_mm=side["section"]["target_excess_sag_mm"])


def write(name,data,check):
    p=HERE/name
    if check:
        assert J(p)==data,p
    else:p.write_bytes((json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--check",action="store_true")
    ap.add_argument("--native",action="store_true",help="cold-open eight Blender scenes and rerender two close-ups")
    opts=ap.parse_args()
    if opts.native:write("NATIVE.json",geometry.run(),opts.check)
    data=dict(custody=custody(),ordinary=ordinary(),native_result_sha256=H((HERE/"NATIVE.json").read_bytes()),
              formal={slot:formal(slot) for slot in ("s02","s03")},formal_positive="unrun_quality_gate",
              scope="Controlled Lee source, shape transfer only to the extent independently shown; no production roll-out.")
    write("RESULT.json",data,opts.check)
    print(data["custody"], {k:len(v["observed_calls"]) for k,v in data["formal"].items()})
