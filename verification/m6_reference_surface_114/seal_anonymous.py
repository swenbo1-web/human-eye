"""Bind all three groups including missing registrations, without true changes."""
from collections import Counter
import gzip
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from receive_current import encode, decode, save, h, require, FROZEN


def seal(index_path, root, index_hash, result_hash):
    body, data = index_path.read_bytes(), (root/"RECEIPT.json").read_bytes()
    require(h(body)==index_hash and h(data)==result_hash, "input_hash")
    plan, rows = decode(body),decode(data)
    missing = plan["not_issued"]
    require(not rows["errors"] and not rows["unissued"] and rows["index"]==index_hash
            and rows["frozen"]==FROZEN and not rows["pilot"]
            and rows["cases"].keys()==plan["status"].keys()==plan["cases"].keys()
            and missing.keys().isdisjoint(rows["cases"]), "coverage")
    subject_ids = {i[:-2] for i in set(missing)|set(rows["cases"])}
    require(len(subject_ids)==80 and set(rows["cases"])|set(missing)==
            {i+"-"+g for i in subject_ids for g in "ABC"},"groups")
    for tag, item in missing.items():
        require(item["stage"]=="M4_registration" and item["issued"]==item["m6_calls"]==0,"missing")
    stats = {}
    for group in "ABC":
        count = Counter()
        for i in sorted(subject_ids):
            k = i+"-"+group
            count["total"]+=1
            if k in missing:
                count["registration_rejected"]+=1
                continue
            row=rows["cases"][k]
            state=plan["status"][k]
            require((row["m4_status"],row["m6_status"])==(state["m4"],state["m6"]), "state")
            pin=row["detail"]
            require(pin["name"]==Path(pin["name"]).name,"bad_name")
            raw=(root/pin["name"]).read_bytes()
            require(h(raw)==pin["sha256"] and len(raw)==pin["bytes"],"detail_hash")
            output=decode(gzip.decompress(raw))
            count["m4_calls"]+=state["calls"][0]
            count["m6_calls"]+=state["calls"][1]
            count["m6_recheck_ns"]+=row["elapsed_ns"]
            if state["m4"]=="unknown":
                count["no_m4_point"]+=1
                require(state["calls"][1]==0,"unexpected_call")
            elif state["m6"]=="unknown":
                count["m6_unconfirmed"]+=1
            else:
                count["confirmed_profiles"]+=1
                require(row["checked_points"]==len(output["stations"])==5,"profile")
            count["stations"]+=row["checked_points"]
            count["context_rays"]+=sum(output.get("context_rays",{}).values())
            count["station_rays"]+=sum(output.get("verification_rays",{}).values())
            count["any_alert"]+=bool(output["priority_indices"])
            for v in output["stations"]:
                count["station_"+v.get("reason",v["status"])]+=1
                count["alerts"]+=int(v["review_sign"]!=0)
        stats[group]=dict(count)
    truth_free=dict(current_index_sha256=index_hash, method=FROZEN, m4=plan["freeze_sha256"],
                    cases=len(rows["cases"]),registration_failures=missing,
                    results_sha256=result_hash, policy=plan["policies"], summary=stats,
                    added_tool_calls=0, writes=0, oracle_available=False)
    print(encode(dict(seal=save(root/"SEALED.json",encode(truth_free)),stats=stats)).decode("ascii"))


if __name__=="__main__":
    seal(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3],sys.argv[4])
