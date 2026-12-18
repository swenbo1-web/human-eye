"""Split both sides of the 676-668 displacement test near the competing illumination modes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import edge_branch as eb
from paths import ensure_isolated


def routes():
    out={}
    for code in ['llh','lll']:
        for name,sign in [('below',1),('above',-1)]:
            out[f'1_{code}_{name}']=1,eb.el.route(code)+[[868,-1,11600,sign]]
    return out


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    eb.driver(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve(),
              routes(),[(.012,5,21),(.0045,6,29)])
