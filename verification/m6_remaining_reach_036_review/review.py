"""Verify the ordinary 036 outputs against wire bytes, native states and independent constraints."""
from base64 import b64decode
from hashlib import file_digest, sha1, sha256
from itertools import product
from pathlib import Path
import importlib.util
import json
import subprocess
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_neighbor_appearance_035_review"))
import budget_probe

REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REMAINING-REACH-036")
WORK = ROOT/"engineering"
FOLDER = "verification/m6_plugin_refine_remaining_reach_036"
PIN = "eaa71a0bd3aee380b85c873566f6d07e17ef338c"
START = "08597d92e7e4b5e1033a98318ae580b6da2a80e4"
DIGEST = "4d9cf599dc17bcd6c56b72734afd1596eec5cf5288d4613749647c3e4478e25c"
ARMS = {"stock":"777585174c472f96b1c3aa6bce36dd1b7433e851","candidate":"4b9beb74dbd242d13b062c4d668a4da2336df4c5"}
TIMED = ("TRANSITION_READ","ACTUAL_TRANSITION_PREVIEW","READ_ASSIST_SUMMARY","REPEAT_ASSIST_SUMMARY","READ_DETECTION_POINTS")


def read(path):
    return json.loads(path.read_bytes())


def git(*args):
    return subprocess.check_output(["git","-C",str(REPO),*args])


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def check_pin(pin):
    p=Path(pin["path"])
    assert p.stat().st_size==pin["bytes"] and digest(p)==pin["sha256"]
    return p


def inventory():
    evidence=json.loads(git("show",f"{PIN}:{FOLDER}/EVIDENCE.json"))
    assert evidence["parent"]==START and git("merge-base","--is-ancestor",START,PIN)==b""
    assert git("rev-parse",evidence["contract"]).decode().strip()=="1ad3e28de48444c69dcb2f76b4719c5d97c99c71"
    for v in evidence["source_files"]:
        assert check_pin(v).read_bytes()==git("show",f"{PIN}:{FOLDER}/"+v["relative"])
    manifest=check_pin(evidence["inventory"])
    assert manifest==ROOT/"RAW_INVENTORY.json" and evidence["inventory"]["sha256"]==DIGEST
    data=read(manifest)
    pins={}
    for row in data["files"]:
        p=check_pin(row).resolve()
        assert p==(ROOT/row["relative"]).resolve() and p.is_relative_to(ROOT.resolve()) and p not in pins
        pins[p]=row["sha256"]
    extras={p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.resolve() not in pins}
    caches={n for n in extras if n.endswith(".pyc") and n.rsplit("/",1)[0] in
            ("stock/src/human_eye_plugin/__pycache__","candidate_compact/src/human_eye_plugin/__pycache__")}
    assert extras-caches <= {"RAW_INVENTORY.json","coordination/CALLBACK_RECEIPT.json"}
    assert len(pins)==data["entries"]==2185 and sum(p.stat().st_size for p in pins)==data["file_bytes"]==826934559
    builds={}
    for arm, commit in ARMS.items():
        folder=ROOT/("candidate_compact" if arm=="candidate" else "stock")
        pack=read(folder/"PRODUCT.json")
        identity=pack["product"]["identity"]
        assert pack["commit"]==pack["product"]["commit"]==commit
        tree={}
        for record in git("ls-tree","-r","-z",commit).split(b"\0"):
            if record:
                metadata,name=record.split(b"\t",1)
                tree[name.decode()]=metadata.split()[2].decode()
        with tarfile.open(check_pin(pack["archive"])) as archive:
            for row in identity["source_files"]:
                name=row["path"]
                payload=archive.extractfile(name).read()
                assert sha256(payload).hexdigest()==row["sha256"]
                assert payload==(folder/"src"/name).read_bytes()
                assert sha1(b"blob "+str(len(payload)).encode()+b"\0"+payload).hexdigest()==tree[name]
        builds[arm]={"sha256":identity["source_sha256"],"source_files":len(identity["source_files"])}
    return pins,{"file_count":len(pins),"bytes":data["file_bytes"],"sha256":DIGEST,"builds":builds,
                 "outside_inventory_pyc":len(caches),"supplementary":sorted(extras-caches-{"RAW_INVENTORY.json"})}


class Wire:
    def __init__(self,path):
        base=path/"ordinary"
        self.path=path
        self.rx={json.loads(line)["id"]:line for line in (base/"RX.jsonl").read_bytes().splitlines(keepends=True)}
        self.tx={json.loads(line)["id"]:line for line in (base/"TX.jsonl").read_bytes().splitlines(keepends=True) if "id" in json.loads(line)}
        self.ids={read(clock)["start_ns"]:int(clock.name.split("_")[0]) for clock in base.glob("*_CLOCK.json")}

    def get(self,name):
        a=read(self.path/(name+".json"))
        clock=a["clock"]
        i=self.ids[clock["start_ns"]]
        assert clock==read(self.path/"ordinary"/f"{i:03d}_CLOCK.json")
        raw=json.loads(self.rx[i])["result"]
        request=json.loads(self.tx[i])["params"]
        assert request["name"]==a["request"]["tool"] and request["arguments"]==a["request"]["arguments"]
        assert json.loads(raw["content"][0]["text"])==a["result"] and raw["isError"]==a["isError"]
        assert len(self.rx[i])==clock["rx_bytes"] and len(self.tx[i])==clock["tx_bytes"]
        images=[sha256(b64decode(v["data"],validate=True)).hexdigest() for v in raw["content"] if v["type"]=="image"]
        return a["result"], clock["received_ns"]-clock["start_ns"],len(self.rx[i]),images


def native_equal(first,second):
    with np.load(first) as a,np.load(second) as b:
        assert set(a.files)==set(b.files)
        assert all(a[k].dtype==b[k].dtype and a[k].shape==b[k].shape and a[k].tobytes()==b[k].tobytes() for k in a.files)


def normal(family,pins,builds):
    stock=WORK/"ordinary_stock_001"/(family+"_open")
    cand=WORK/"ordinary_candidate_001"/(family+"_open")
    paired = []
    for path,arm in ((stock,"stock"),(cand,"candidate")):
        wire=Wire(path)
        assert json.loads(wire.rx[1])["result"]["_meta"]["human_eye"]["source_sha256"]==builds[arm]["sha256"]
        records={n:wire.get(n) for n in TIMED}
        image_hashes=wire.get("COMPLETE_WIRE")[3]
        assert len(image_hashes)==6
        saved=wire.get("SELECTED_AND_SAVED")[0]
        reopen=read(path/"PRODUCT_REOPEN.json")
        assert reopen["verified"] and reopen["saved_file_unchanged"] and digest(Path(saved["path"]))==saved["saved_sha256"]==reopen["saved_file"]["sha256"]
        states=reopen["verification"]["readback"]["last_stroke"]["geometry_by_weight"]
        assert states["1/1"]==saved["evaluated_geometry_sha256"] and states["1/0"]==saved["selected_geometry_sha256"]
        assert states["0/0"]==saved["base_geometry_sha256"]
        outcome=read(path/"RESULT.json")
        assert outcome["gui_close"]["exit_code"]==0 and outcome["gui_close"]["released_port"]
        paired.append((records,image_hashes,states,outcome["wall_ns"]))
    a,b=paired
    assert a[1:3]==b[1:3]
    for n in ("ORIGINAL_NATIVE_ARRAYS.npz","SELECTED_MEDIUM_ARRAYS.npz","ACTUAL_TRIAL_ARRAYS.npz"):
        native_equal(stock/n,cand/n)
    budget_probe.ROOT=cand.parent
    independent=budget_probe.evaluate(family,pins)
    recomputed=independent["conservative_padding_mm"]["0.002"]
    now=b[0]["ACTUAL_TRANSITION_PREVIEW"][0]
    proof=now["transition_detection"]["remaining_reach"]
    observed=now["transition_detection"]["observed_repair"]
    assert observed["before_remaining_dent_points"]==independent["baseline_above"] and observed["trial_remaining_dent_points"]==independent["actual_trial_above"]
    assert proof["basis_preview_ref"]==now["selected_preview_ref"]!=now["preview_ref"]
    assert proof["basis_geometry_sha256"]==b[2]["1/0"]
    assert proof["basis_reference_sha256"]==independent["reference_sha256"]
    assert proof["basis_counts"]=={"fixed_by_existing_scope":recomputed["already_excluded_by_current_stroke"],
        "individual_peak_or_original_edge":recomputed["further_individual_edge_or_peak_exclusions"],
        "additional_shared_budget_bound":recomputed["additional_unavoidable_count_from_sum"]}
    lower=proof["at_least_known_points_still_above_tolerance"]
    assert lower==recomputed["min_still_above_with_all_three_bounds"] and proof["requests_further_edit"] is False
    detection=b[0]["READ_DETECTION_POINTS"][0]["transition_detection"]
    points=detection["points"]
    threshold=detection["thresholds_mm"]
    margin=2*(threshold["confirmed_outside"]-threshold["tolerance"])
    improved=sum(abs(row["before_signed_residual_mm"])-abs(row["signed_residual_mm"])>margin for row in points)
    assert improved==observed["confirmed_improved_points"] and observed["comparable_points"]==len(points)==independent["sampled"]
    for n in TIMED[1:]:
        det=b[0][n][0]["transition_detection"]
        assert det["observed_repair"]==observed and det["remaining_reach"]==proof
        assert det["coordinate_checks"]["status"]=="pass" and not any(det["coordinate_checks"]["violation_counts"].values())
        left=a[0][n][0]["transition_detection"]["point_visibility_work"]
        for side,right in det["point_visibility_work"].items():
            assert all(left[side][k]==v for k,v in right.items() if not k.endswith("_wall_ns"))
    elapsed=[sum(data[0][n][1] for n in TIMED)/1e9 for data in paired]
    growth=max(b[0][n][2]-a[0][n][2] for n in TIMED)
    assert growth<=2048 and proof["wall_ns"]<=100_000_000 and elapsed[1]-elapsed[0]<=max(2,.25*elapsed[0])
    return {"observed":observed,"moved":independent["actual_moved"],"lower_bound":lower,"distinct_reasons":proof["basis_counts"],
            "identical_ordinary_images":len(b[1]),"independent_saved_states":len(b[2]),"matched_seconds":elapsed,
            "complete_seconds":[s[3]/1e9 for s in paired],"proof_ms":proof["wall_ns"]/1e6,"max_reply_growth_bytes":growth}


def boundary():
    result={}
    for family in ("face","richie"):
        base=WORK/"ordinary_candidate_001"/(family+"_fixed_on_trial_ray")
        wire=Wire(base)
        attempt=wire.get("ACTUAL_TRANSITION_PREVIEW")[0]
        retained=wire.get("READ_RETAINED_MEDIUM")[0]
        assert attempt["status"]=="no_repair" and attempt["selected_draft_restored_exactly"]
        assert retained["preview_ref"]==attempt["preview_ref"]!=attempt["rejected_trial_ref"]
        assert "remaining_reach" not in retained["transition_detection"] and "observed_repair" not in retained["transition_detection"]
        native_equal(base/"CALLBACK_RESTORED_ARRAYS.npz",base/"SELECTED_MEDIUM_ARRAYS.npz")
        result[family+"_rollback"]="selected_medium_restored"
    face=Wire(WORK/"regressions_001/face_point_only").get("READ_DETECTION_POINTS")[0]["transition_detection"]
    hidden=[r for r in face["points"] if r["classification"]=="unknown"]
    assert len(hidden)==1 and hidden[0]["source_vertex"]==7310 and hidden[0]["new_displacement_mm"]==0
    assert not hidden[0]["within_authorized_write_support"] and face["remaining_reach"]["comparable_points"]==209
    result["statically_hidden_face"]={"comparable":209,"unknown_untouched":7310}
    richie=Wire(WORK/"regressions_001/richie_point_only")
    opt=richie.get("ACTUAL_TRANSITION_PREVIEW")[0]
    stay=richie.get("READ_RETAINED_MEDIUM")[0]["transition_detection"]
    assert opt["status"]=="no_repair" and "visible_draft_face_unverified" in opt["reason"]
    assert "remaining_reach" not in stay and "observed_repair" not in stay
    wrong=Wire(WORK/"regressions_001/face_wrong_layer").get("WRONG_LAYER")[0]
    assert wrong["status"]=="error" and wrong["executed"] is False and wrong["allow_action"] is False
    result["missing_required_richie_point"]=opt["reason"]
    result["wrong_layer"]=wrong["error"]
    historical=read(ROOT/"secondary/ordinary_001/historical/ACTUAL_HISTORICAL_REVIEW.json")["body"]["transition_detection"]
    assert historical["binding"]["historical_trial"] and "remaining_reach" not in historical and historical["center"]["target_depth_mm"] is None
    result["archived_occluded_center"]={"phase":historical["binding"]["phase"],"depth_mm":None,"has_condition_bound":False}
    wind=Wire(ROOT/"secondary/ordinary_001/fengchi")
    checks=wind.get("DRAFT_PROTECTION")[0]["checks"]
    measurement=wind.get("NO_REFERENCE_MEASURE")[0]
    assert measurement["status"]=="target_depth_unknown" and measurement["target_depth_mm"] is None
    assert checks["outside_support_changes"]==0 and not any(checks["hard_position_changes"].values())
    result["no_reference_wind"]={"actual_moved":checks["actual_changed_vertices"],"depth_mm":None,
                                  "outside_moved":0,"hard_moved":0}
    return result


def independent_small_cases():
    # For a chosen subset, propagate *necessary lower* cumulative movements through the
    # entire three-point chain. The componentwise least field is an exact continuous
    # feasibility witness when it fits the caps. Integer eighths avoid roundoff.
    src=ROOT/"candidate_compact/src/human_eye_plugin/local_refine_reach.py"
    spec=importlib.util.spec_from_file_location("verified_036",src)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    n=0
    for gaps in product((1,5,13),repeat=3):
        for active in ((True,True,True),(True,False,True),(False,True,True)):
            for budget in (0,4,9,16):
                for widths in ((2,5),(7,3)):
                    for old in ((0,0,0),(1,2,1)):
                        best=3
                        for selected in product((False,True),repeat=3):
                            field=[old[i]+(max(0,gaps[i]-2) if selected[i] else 0) for i in range(3)]
                            for _ in range(2):
                                for i,j,w in ((0,1,widths[0]),(1,2,widths[1])):
                                    field[i]=max(field[i],field[j]-w)
                                    field[j]=max(field[j],field[i]-w)
                            added=[field[i]-old[i] for i in range(3)]
                            if sum(added)<=budget and all(y<= (8 if can else 0) for y,can in zip(added,active)) and max(field)<=12:
                                best=min(best,sum(g-d>2 for g,d in zip(gaps,added)))
                        cert=mod.prove_remaining_reach(np.array(gaps)/8,np.ones(3,bool),np.ones(3,bool),
                            np.array(active),np.array(old)/8,np.array([[0,1],[1,2]],dtype=int),np.array(widths)/4,
                            maximum_extra_mm=1,maximum_cumulative_mm=1.5,maximum_gradient=.5,extra_total_mm=budget/8,
                            threshold_mm=.25,gap_error_mm=0,geometry_error_mm=0)
                        assert cert["at_least_known_points_still_above_tolerance"]<=best
                        n+=1
    return n


if __name__=="__main__":
    pins, archive=inventory()
    result={"inventory":archive,"normal":{k:normal(k,pins,archive["builds"]) for k in ("face","richie")},
            "controls":boundary(),"exact_continuous_control_comparisons":independent_small_cases(),
            "decision":"accept_isolated_reference_bound"}
    (HERE/"RESULTS.json").write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode("utf8"))
    print(result["decision"],result["exact_continuous_control_comparisons"])
