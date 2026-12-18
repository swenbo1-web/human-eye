"""Check the post-reveal research archive, including original receipt names."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,save,need
import prospect_names
import prospect_check as ec


def audit(archive,sha):
    prospect_names.install()
    a,d=ec.inputs(sha,archive)
    result=ec.inspect(a,d)
    result.update(chart=ec.CHARTS,scores=sha)
    print(result['totals'])
    print(result['earlier'],result['later'],result['different'])
    return result


if __name__=='__main__':
    ensure_isolated()
    p=Path(sys.argv[1]).resolve(strict=True)
    d=audit(p,sys.argv[2])
    if len(sys.argv)==4:
        print(save(Path(sys.argv[3]),d))
