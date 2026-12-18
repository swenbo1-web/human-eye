"""Repeat the conic search with a more reliable active-set tangent."""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shadow_try as st
import shadow_tangent as tm
from paths import HERE,ensure_isolated


if __name__=='__main__':
    ensure_isolated()
    st.sf.simplex=tm.simplex
    q=Path(sys.argv[1]).resolve()
    st.execute(q,q/sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
