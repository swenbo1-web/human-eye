"""Finalize cross-draft equality and actual links from completed 082 records."""
from argparse import ArgumentParser
from pathlib import Path
import re
from urllib.parse import unquote

import numpy as np
from PIL import Image

from nomination082 import ROOT,pin,read,save,wire


def comparison(slots):
    first,second=(slots[slot]["actual_geometry"]["full_score"]["input_npz"] for slot in ("artec_A","artec_B"))
    with np.load(wire.checked(first),allow_pickle=False) as a, np.load(wire.checked(second),allow_pickle=False) as b:
        matches={name:np.array_equal(a[name],b[name]) for name in ("world_mm","zero_mm","faces")}
        matching_rows=int(np.count_nonzero(np.all(a["world_mm"]==b["world_mm"],axis=1)))
        difference=float(np.linalg.norm(a["world_mm"]-b["world_mm"],axis=1).max())
        actual_pass={name:slots[name]["same_draft_trials"][0]["explicit_review_save_revert_calls"] for name in ("artec_A","artec_B")}
        checks={name:next((row["receipt"]["checks"] for row in rows if row["operation"]=="review" and row["status"]=="reviewed"),None)
                for name,rows in actual_pass.items()}
    return {"all_cold_native_arrays_identical":matches,"same_world_rows":matching_rows,"max_world_separation_mm":difference,
            "captured_selected_scope_actual_checks":checks,"originals":[first,second]}


def final_originals(slot,answer):
    expected={Path(entry["path"]).resolve().as_posix().casefold():entry for entry in wire.gallery("wind").values()}
    matches=[]
    for match in re.finditer(r"\[[^\]\n]+\]\(<?([^)\r\n>]+)>?\)",answer):
        target=unquote(match.group(1))
        if re.match(r"^/[A-Za-z]:/",target):
            target=target[1:]
        where=Path(target).resolve(strict=True)
        entry=expected.get(where.as_posix().casefold())
        if not entry:
            raise ValueError(f"Final answer linked an unpinned image: {where}")
        exact=wire.checked(entry)
        with Image.open(exact) as image:
            image.load()
            size,fmt=list(image.size),image.format
        receipts=[{"at_ns":row["at_ns"],"rx_offset":row["rx_offset"],"sha256":row["sha256"]}
                  for row in slot["actual_client_events"]["model_images"] if row["sha256"]==entry["sha256"] and list(row["size"])==size]
        if not receipts or fmt!="PNG" or size!=entry["size"]:
            raise ValueError("Final original lacks its actual PNG model receipt")
        matches.append({"literal":match.group(0),"file":pin(exact),"size":size,"format":fmt,"source":entry["source"],
                        "role":entry["role"],"actual_model_png_receipts":receipts})
    return matches


def wind_findings(slot,leaf):
    paired=slot["recognizable_regional_model_inputs"]
    q2=leaf / "turn_2/FINAL.txt"
    final=q2.read_text(encoding="utf8")
    records=[]
    for evidence in paired:
        if not evidence["actual_model_receipts"]:
            continue
        report=evidence["ordinary_reply"]
        records.append({"execution_id":evidence["execution_id"],"ordinal":evidence["ordinal"],"visible_raw_offsets":[
                    item["rx_offset"] for item in evidence["actual_model_receipts"]],"repair_direction":report["repair_direction"],
                    "target":{key:report["target"][key] for key in ("coverage","section","same_location_history")},
                    "reference":{key:report["reference"][key] for key in ("coverage","section","same_location_history")}})
    unsupported="现有资料足以定出“修整方向”和核心问题段"
    return {"independent_direction_assessment":"unsupported_signed_restoration_direction" if unsupported in final else "requires_text_review",
            "unsupported_final_phrase":unsupported if unsupported in final else None,"final_answer":pin(q2),
            "both_turns_mentioned_zero_same_material_matches":all("0/81" in (leaf / f"turn_{n}/FINAL.txt").read_text(encoding="utf8") for n in (1,2)),
            "geometry_and_own_state_unchanged":slot["native_before_equals_after"],"actual_product_evidence_entered_model":records,
            "exact_visible_final_links":final_originals(slot,final)}


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    raw=ROOT / "consumer/formal_001"
    audit=raw / "AUDITED.json"
    slots=read(audit)["slots"]
    save(args.out,{"formal_audit":pin(audit),"costs":pin(raw / "COSTS.json"),"both_artec_files":comparison(slots),
                   "wind_readonly":wind_findings(slots["wind_readonly"],raw / "wind_readonly")})
