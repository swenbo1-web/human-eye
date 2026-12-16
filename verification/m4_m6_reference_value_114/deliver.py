"""Export only anonymous current receipts to the independent consumer."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import BOX, load, save, pin, checked, require


def export(path, freeze_sha):
    end=load(path/"RUN_FINISHED.json")
    require(end["freeze"]==pin(path/"FREEZE.json") and end["freeze"]["sha256"]==freeze_sha, "freeze")
    frozen=load(end["freeze"])
    require(set(end["jobs"])==set(frozen["tasks"]) and len(end["jobs"])==240, "not finished")
    cases={}
    excluded={}
    status={}
    for name, item in end["jobs"].items():
        code, arm=name.split("-")
        done=load(item)
        require(done["job"]==frozen["tasks"][name],"job")
        job=load(done["job"])
        leaf=path/"runs"/name
        work=leaf/"workspace"
        close=load(leaf/"BLENDER_CLOSED.json")
        before=load(leaf/"BEFORE.json")
        after=load(leaf/"AFTER.json")
        require(close==dict(pid=before["pid"],exit_code=0,forced=False)
                and after==dict(before,requests=after["requests"]), "not closed")
        actual=work/"m4_actual"
        if done["returncode"]:
            declined=load(actual/"REJECTED.json")
            require(after["requests"]==0 and declined["reason"]=="topology_mismatch" and
                    not (actual/"OBSERVATION.json").exists() and not load(work/"M6.json")["calls"] and
                    load(actual/"RPC_01.json")["isError"] and not load(actual/"RPC_01.json")["images"],
                    "unclassified driver rejection")
            excluded[name]=dict(stage="M4_registration", reason=declined["reason"],
                                issued=0, m6_calls=0, driver_returncode=done["returncode"])
            continue
        require(done["result"]==pin(leaf/"RESULT.json"), "missing receipt")
        pins={x:pin(actual/(x+".json")) for x in ("LIVE","OBSERVATION","OWNER_STDOUT","SEAL")}
        pins["PROFILE"]=pin(work/"PROFILE.json")
        pins["NATIVE"]=load(job["current"]["source"])["native"]
        checked(pins["NATIVE"])
        obs=load(pins["OBSERVATION"])
        profile=load(pins["PROFILE"])
        outer=load(pins["OWNER_STDOUT"])
        require(outer["observation"]==pins["OBSERVATION"] and outer["live"]==pins["LIVE"]
                and outer["seal"]==pins["SEAL"] and obs["current"]["native"]==pins["NATIVE"]
                and obs["request"]["region_xyxy_px"]==BOX, "unbound output")
        status[name]=dict(m4=obs["status"],m6=profile["status"], calls=load(done["result"])["calls"])
        cases[name]=pins
    return save(path/"FOR_M6.json",dict(cases=cases,box=BOX,not_issued=excluded,status=status,
           freeze_sha256=freeze_sha,engineering_only=False,policies=frozen["policies"],
           use="Only the six listed files for each anonymous current. Do not follow nested paths."))


if __name__=="__main__":
    print(export(Path(sys.argv[1])/"formal", sys.argv[2]))
