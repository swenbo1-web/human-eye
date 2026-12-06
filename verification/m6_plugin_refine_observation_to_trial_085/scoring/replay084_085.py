"""Verify the actual 084 pretrial choice and its first model-visible arrival for 085."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

from PIL import Image


HERE=Path(__file__).resolve().parent
VERIFY=HERE.parents[1]
sys.path.insert(0,str(VERIFY / "m6_plugin_refine_cheekward_center_direction_084/scoring"))
from ordinary084 import observed_sections
from section084 import PairedSection,pin,read,save


RUNS=Path("D:/HumanEye/runs")
ROOT=RUNS / "M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085"
CONTRACT="b7e1f960"
PREDECESSOR=RUNS / "M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084/consumer/formal_001/artec_B"


def fixed_book():
    name="verification/m6_observation_to_trial_085/CASEBOOK.json"
    raw=subprocess.check_output(["git","show",f"{CONTRACT}:{name}"],cwd=HERE)
    return json.loads(raw),{"git":f"{CONTRACT}:{name}","bytes":len(raw),"sha256":sha256(raw).hexdigest()}


def service(path,identities):
    result={}
    with path.open("rb") as stream:
        while blob:=stream.readline():
            packet=json.loads(blob)
            identity=packet.get("id")
            if identity in identities:
                if identity in result:
                    raise ValueError(f"Duplicate ordinary RPC {identity}")
                result[identity]=(packet,sha256(blob).hexdigest())
    if set(result)!=set(identities):
        raise ValueError("Missing actual service exchange")
    return result


def decode(parts):
    text=[part["text"] for part in parts if part.get("type")=="text"]
    if len(text)!=1:
        raise ValueError("Ambiguous ordinary application caption")
    return json.loads(text[0])


def image_digest(encoded):
    data=b64decode(encoded,validate=True)
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.format!="PNG" or image.size!=(1440,1440):
            raise ValueError("The actual registered original is not a full PNG")
    return sha256(data).hexdigest()


def model_matches(leaf,bodies,images):
    log=leaf / "app_protocol/RX.jsonl"
    times={item["offset"]:item for line in (leaf / "app_protocol/RX_TIMES.jsonl").open("rb") if (item:=json.loads(line))}
    positions={}
    with log.open("rb") as stream:
        while True:
            offset=stream.tell()
            line=stream.readline()
            if not line:
                break
            packet=json.loads(line)
            if packet.get("method")!="rawResponseItem/completed":
                continue
            params=packet["params"]
            tool=params["item"]
            if tool.get("type")!="custom_tool_call_output" or not isinstance(parts:=tool.get("output"),list):
                continue
            descriptions=[]
            for i,item in enumerate(parts):
                if item.get("type")!="input_text":
                    continue
                try:
                    value=json.loads(item["text"])
                except ValueError:
                    continue
                description=next((rpc for rpc,caption in bodies.items() if value==caption),None)
                if description is not None:
                    descriptions.append((i,description))
            for i,rpc in descriptions:
                if rpc in positions:
                    continue
                stop=next((second for second,_ in descriptions if second>i),len(parts))
                encoded=[part["image_url"] for part in parts[i+1:stop] if part.get("type")=="input_image"]
                found=[image_digest(uri.removeprefix("data:image/png;base64,")) for uri in encoded]
                if rpc in images and found!=images[rpc]:
                    raise ValueError("Actual model-original bytes do not match the ordinary production bytes")
                when=times[offset]
                if len(line)!=when["bytes"]:
                    raise ValueError("Actual model input timing points to another raw frame")
                positions[rpc]={"offset":offset,"raw_frame_sha256":sha256(line).hexdigest(),"at_ns":when["at_ns"],
                                "thread":params["threadId"],"turn":params["turnId"],"output_index":i,"true_model_pngs":found}
    if set(positions)!=set(bodies):
        raise ValueError("At least one original ordinary result was not actually received by the model")
    return positions


def budget(leaf,end_times):
    ledger=leaf / "BUDGET.sqlite"
    with sqlite3.connect(ledger.as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
        conn.row_factory=sqlite3.Row
        gate=dict(conn.execute("select * from gate").fetchone())
        outer=[dict(row) for row in conn.execute("select * from requests order by sequence")]
        children=[dict(row) for row in conn.execute("select * from m4_business_083 order by ordinal")]
    timeline={}
    for stage,when in end_times.items():
        a=sum(row["admitted"]==1 and row["decided_ns"]<=when for row in outer)
        b=sum(row["admitted"]==1 and row["checked_ns"]<=when for row in children)
        timeline[stage]={"at_ns":when,"after_window_start_ns":when-gate["begin_ns"],"outer_admitted":a,"nested_admitted":b,
                         "remaining":gate["cap"]-a-b}
    return {"ledger":pin(ledger),"outer_rows":outer,"child_rows":children,"gate":gate,"timeline":timeline}


def main(out):
    fixed,casebook=fixed_book()
    files={}
    for rel,expected in fixed["084_wire"].items():
        source=pin(RUNS / rel)
        if source["sha256"]!=expected:
            raise ValueError(f"Frozen 084 ordinary raw wire changed: {rel}")
        files[Path(rel).name]=source
    identities=(6,7,8,9,10,12,13)
    sent=service(Path(files["IN.jsonl"]["path"]),identities)
    received=service(Path(files["OUT.jsonl"]["path"]),identities)
    args={identity:item[0]["params"]["arguments"] for identity,item in sent.items()}
    bodies={identity:decode(item[0]["result"]["content"]) for identity,item in received.items()}
    png={identity:[image_digest(part["data"]) for part in received[identity][0]["result"]["content"] if part["type"]=="image"]
         for identity in (6,7)}
    if list(png.values())!=fixed["observation"]["raw_png_sha256_per_reply"] or [args[i]["target"]["box"] for i in (6,7)]!=fixed["observation"]["boxes_in_original_order"]:
        raise ValueError("The actual A/B point replay no longer uses the frozen region and photographs")
    original=bodies[6]["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
    exact,=bodies[10]["next_actions"]["prepare_with_confirmed_strength"]
    chosen,=original["choose_strength"]
    args_when_chosen={**original["arguments"],"strength":chosen}
    details=fixed["engineering_only"]
    if not (original["tool"]==exact["tool"] and args_when_chosen==exact["arguments"] and chosen in details["strength_options"] and
            args_when_chosen["target"]["pixel"]==details["point"] and args_when_chosen["reference"]["pixel"]==details["reference_point"] and
            bodies[10]["target"]["triangle"]==bodies[10]["reference"]["triangle"]==details["source_face"] and
            bodies[10]["relative_target_minus_reference"]==details["wire_difference_mm"]):
        raise ValueError("The first regional candidate and actual later exact point differ")
    bind=bodies[12]["next_actions"]["bind_reconstruct_eye"]["arguments"]
    if not (args[13]["region_ref"]==bind["region_ref"] and bind["region_ref"]["source_triangle_indices"]==[details["source_face"]] and
            args[13]["protect"]==[*bind["protect"],"other_skin"] and "hard_features" in bodies[13]["error"]):
        raise ValueError("The original bind refusal did not preserve the actual selected point and valid groups")
    arrival=model_matches(PREDECESSOR,{i:bodies[i] for i in (6,7,10)},png)
    terminal=read(PREDECESSOR / "RESULT.json")
    posted=terminal["turns"][1]["receipt"]
    posted_path=Path(posted["path"])
    if pin(posted_path)!=posted:
        raise ValueError("The issued second-turn receipt changed")
    times={"both_regions_arrived":max(arrival[i]["at_ns"] for i in (6,7)),
           "second_question_start":read(posted_path)["posted_ns"],"exact_arrived":arrival[10]["at_ns"],
           "combined_attempts_complete":read(PREDECESSOR / "COMBINED_BUSINESS_ATTEMPTS.json")["budget"]["closed_ns"]}
    ledger=budget(PREDECESSOR,times)
    if [stage["remaining"] for stage in ledger["timeline"].values()]!=fixed["observation"]["stage_remaining"]:
        raise ValueError("The actual shared scene business meter disagrees with 085 frozen stage counts")
    independent=observed_sections(bodies[10],PairedSection())
    stations=independent["independent_original_sections"]
    if not (stations and stations["paired_stations"]==15 and abs(stations["current_minus_historical_horizontal_relief_mm"]-details["wire_difference_mm"])<.021):
        raise ValueError("Detached native/camera section could not cross-check the actual 73271 claim")
    save(out,{"casebook":casebook,"actual_084_pinned_wires":files,"actual_model_receipt":arrival,"actual_shared_meter":ledger,
              "chosen_arguments_if_explicitly_selected":args_when_chosen,"already_available_after_first_region_read_only":True,
              "correct_old_bind_hard_features":bind,"actual_old_bind_refusal":{"request":args[13],"body":bodies[13]},
              "independent_actual_73271_two_view_section":independent,"no_actual_old_preview":terminal["native_before"]==terminal["native_after"]})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    output=cli.parse_args().out
    output.parent.mkdir(parents=True,exist_ok=True)
    main(output)
