"""Rebuild a summary after mixed int/string keys stopped JSON sorting.

Keep the original empty file and the six individual original leaves.
All numerical bounds are checked again without running an optimizer.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exchange_tree as et
from paths import HERE,need,ensure_isolated,save,pin,loaded,hashed,sources_lock

OLD='8542fccdaf0913fdcd1f14b4936adb195caf6fb1fa0b52f6c40b23a65e021b20'


def rebuild(root):
    d=root/'resolve_edges_001'
    note=pin(d/'END.json')
    q=(HERE/'exchange_tree.py').read_bytes()
    need(hashed(q.replace(b'receipts[str(i)]=save',b'receipts[i]=save'))==OLD and note['bytes']==0)
    methods=sources_lock([HERE/m for m in ('edge_design.py','edge_cover.py','tree_receipt.py',
                     'slope_closure.py','exchange_tree.py')])
    j,a,left=et.sp.remaining()
    trees={}
    checks={}
    for i in (0,2,3,4,7,10):
        p=pin(d/f'{i}.json')
        trees[i]=loaded(p)
        checks[i]=dict(item=p,score=et.ed.ec.audit(j,et.ep.switch(a,left[i]),trees[i]))
    meta=save(d/'END_RECOVERED.json',dict(error='TypeError mixed int/str key sort',previous=OLD,empty=note,
                methods=methods,checks=checks,series=pin(d/'retried.json'),parent=et.PARENT))
    f=d/'exchange_root.json.gz'
    et.ui.pack.export(f,dict(schema=1,units='metres',source=meta['sha256'],trees=trees,prior=et.sp.MORE))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    rebuild(Path(sys.argv[1]).resolve())
