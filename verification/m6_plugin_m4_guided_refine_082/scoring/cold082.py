"""Independently open the model's actual selected output in a new Blender process."""
from pathlib import Path
import subprocess
from time import perf_counter_ns

from nomination082 import HERE,pin,read,save,wire
from score078 import draft_score


SNAPSHOT = HERE.parents[1] / "m6_plugin_model_guided_reference_077/consumer/snapshot077.py"


def ordinary_saves(leaf,calls,result):
    rows=[]
    for call in calls:
        if call["operation"]!="commit" or call["status"]!="saved" or call["is_error"]:
            continue
        commit=call["body"]
        candidate={"path":commit["path"],"sha256":commit["saved_sha256"],"bytes":commit["bytes"]}
        actual=wire.checked(candidate)
        if not actual.is_relative_to((leaf / "delivery").resolve()):
            raise ValueError("An ordinary save must remain in its private delivery directory")
        model_file=result.get("model_saved")
        same=bool(model_file and candidate["bytes"]==model_file.get("bytes") and candidate["sha256"]==model_file.get("sha256")
                  and Path(model_file["path"]).resolve(strict=True)==actual)
        rows.append({"source":pin(actual),"preview_ref":commit["preview_ref"],"execution_id":call["execution_id"],
                     "operation_id":commit["operation_id"],"wire_sent_ns":call["wire_sent_ns"],
                     "wire_returned_ns":call["wire_returned_ns"],"model_saved_record_matches":same})
    return rows


def independent_geometry(leaf,calls,result,subject):
    tried=[call for call in calls if call["operation"]=="preview" and call["status"]=="previewed"]
    if not tried:
        return {"status":"no_model_preview","same_native_before_and_after":bool(result.get("native_before")) and
                result.get("native_before")==result.get("native_after")}
    saves=ordinary_saves(leaf,calls,result)
    stored = result.get("model_saved") or (saves[0]["source"] if len(saves)==1 else None)
    accepted=[call for call in calls if call["operation"]=="commit" and call["status"]=="saved"]
    if stored:
        if len(accepted)!=1:
            raise ValueError("An actual saved draft requires one matched ordinary commit")
        matches=[call for call in tried if call["preview_ref"]==accepted[0]["preview_ref"]]
        if len(matches)!=1:
            raise ValueError("Saved geometry does not point to an actual preview")
        preview=matches[0]
        source=wire.checked(stored)
        commit=accepted[0]["body"]
        if (commit["saved_sha256"]!=stored["sha256"] or commit["bytes"]!=stored["bytes"] or
                Path(commit["path"]).resolve(strict=True)!=source or not all(commit[key]==preview["body"][key] for key in
                    ("evaluated_geometry_sha256","shape_key_coordinate_sha256","layer"))):
            raise ValueError("Selected saved file and actual preview have different identities")
        kind="model_selected_delivery" if result.get("model_saved") else "ordinary_commit_wrote_but_runner_final_did_not_confirm"
    else:
        preview=tried[0]
        source=None
        expected=preview["body"].get("evaluated_geometry_sha256")
        for manifest in (leaf / "delivery/.local_refine_views").rglob("RENDER_REQUEST.json"):
            data=read(manifest)
            if data.get("expected_geometry_sha256")==expected:
                source=wire.checked(data["snapshot"])
                if source.is_relative_to(leaf.resolve()):
                    break
                source=None
        if source is None:
            return {"status":"actual_trial_without_an_independently_reopenable_snapshot","preview_ref":preview["preview_ref"]}
        kind="actual_trial_render_snapshot_only"
    body=preview["body"]
    layer=body.get("layer")
    if not isinstance(layer,str) or not layer or not source.is_relative_to(leaf.resolve()):
        raise ValueError("Cold proof requires the seen ordinary trial layer in an owned file")
    scope=body["scope_ref"]
    active=[call for call in calls if call["operation"]=="bind" and call["status"]=="bound"
            and call["body"].get("scope_ref")==scope]
    bound={"value":{"hard_protected_vertices":active[0]["body"]["hard_protected_vertices"]}} if active else None
    report=leaf / "independent_082_native"
    report.mkdir()
    if bound:
        save(report / "ACTUAL_SCOPE_HARD_PROTECTION.json",bound)
    config=report / "JOB.json"
    save(config,{"source":pin(source),"object":subject,"layer":layer})
    args=["D:/Tools/blender5.2/blender.exe","--factory-startup","--background","--disable-autoexec",str(source),
          "--python-exit-code","1","--python",str(SNAPSHOT),"--",str(config)]
    start=perf_counter_ns()
    with (report / "BLENDER.log").open("xb") as output:
        child=subprocess.Popen(args,stdout=output,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            child.wait(timeout=45.)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5.)
        finally:
            save(report / "PROCESS.json",{"pid":child.pid,"exit_code":child.returncode,"wall_ns":perf_counter_ns()-start,
                   "command":args,"owned_handle_waited":child.returncode is not None})
    if child.returncode!=0:
        raise RuntimeError("The independent Blender process did not read the selected file")
    own=read(report / "REOPENED.json")
    if own["pid"]!=child.pid or not own.get("restored_equal") or own["native_sha256"]!=pin(report / "NATIVE.npz")["sha256"]:
        raise ValueError("Cold process, source and reversible geometry do not share one receipt")
    score=draft_score(report / "NATIVE.npz",report / "ACTUAL_SCOPE_HARD_PROTECTION.json" if bound else None)
    answer={"status":kind,"actual_preview_ref":preview["preview_ref"],"native_preview_operation":preview["execution_id"],
            "declared_affected_control_vertices":body.get("affected_control_vertices"),"scope_ref":scope,"source":pin(source),
            "editable_layer":layer,"actual_bound_masks_in_external_receipt":bool(bound),"cold_reopened":pin(report / "REOPENED.json"),
            "cold_process":pin(report / "PROCESS.json"),"full_score":score}
    save(report / "SCORE.json",answer)
    return answer
