"""Post-lock replay. The archive writer called the stage 'stage', not 'step'."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,save,need
import prospect_names
import prospect_check as ec

DIGEST='2ebb611d0d8d74ab46d66e4007e10d8936c2fb678c32935cab1b1b3a750480d7'


def load():
    prospect_names.install()
    a,data=ec.inputs(DIGEST)
    for q in data['measurements'].values():
        need('step'not in q and q['stage']in (0,1,4,16))
        q['step']=q['stage']
    return a,data


def audit():
    a,data=load()
    result=ec.inspect(a,data)
    result.update(chart=ec.CHARTS,scores=DIGEST)
    print(result['totals'])
    print(result['earlier'],result['later'],result['different'])
    return result


if __name__=='__main__':
    ensure_isolated()
    result=audit()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),result))
