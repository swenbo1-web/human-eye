"""Reconcile the two cleanup ledgers against actual bytes, without writing."""
from pathlib import Path
from collections import Counter
import sys
import json
import argparse

sys.path.insert(0,str(Path(__file__).resolve().parent))
import retention as r
import cold

FIRST = 'fcbd6b508a0ef2e49321ae9a9362308819b1a15f0e65632196a7787d8fed6ff0'
HISTORY = 'caaffe230b6680e876dda4621c03db7c44dcd8ff71a0299c9a578e1f9f1d7bd7'


def audit(d,deep=False):
    root=d.parent
    r.require(d.is_absolute() and d.is_dir() and d.resolve()==d,d)
    plan=r.locked(d/'plan.json',FIRST)
    history=r.locked(d/'cold-plan.json',HISTORY)
    rows=r.owned(root)
    r.require(set(rows)==set(plan['files']),"scope")
    r.verify_archive(d,plan,rows)
    r.require(r.allocated(d/'recovery.zip')==plan['archive_allocation'],"archive")
    retired=[json.loads(line) for line in (d/'retired.jsonl').read_text(encoding='utf8').splitlines()]
    r.require(len(rows)==len(retired) and {k:tuple(t) for k,*t in retired}==rows,"retired")
    for k in rows:
        r.require(not r.file_at(root,k).exists(),k)
    temp=json.loads((d/'TEMP_DONE.json').read_bytes())
    r.require((d/'TEMP_PLAN.json').read_bytes()==(d/'TEMP_DONE.json').read_bytes(),"work copies")
    r.require(len(temp['files'])==2 and temp['sha256']=='003c5c135b14eb2f8321298533e1424e574473f66a274960107fe0a8c13318ac',"tmp")
    r.check(Path(temp['source']),4508,temp['sha256'])
    for rel in temp['files']:
        r.require(not r.safe(Path(temp['root']),rel).exists(),rel)
    summary=Counter(retired=len(rows)+len(temp['files']),retired_bytes=sum(v[1] for v in rows.values())+temp['bytes'],
                    release_allocation=sum(v[0] for v in plan["files"].values())+temp["allocated"])
    for before,after in [('merge','verify-links'),('compress','verify-compression')]:
        r.require(r.digest(d/(before+'.jsonl'))==r.digest(d/(after+'.jsonl')),after)
    counts=Counter()
    for name,t in history['groups'].items():
        if deep:
            cold.verify_scope(root,name,t)
        for role,group in t["links"]:
            paths=[root/name/k for k in group]
            if deep:
                cold.verify_links(paths,list(group.values()))
            counts.update(groups=1,paths=len(paths),redundant=len(paths)-1,
                          linked_saving=sum(v[6] for v in group.values())-r.allocated(paths[0]))
        for k,pin in t["compress"].items():
            file=root/name/k
            if deep:
                s=r.check(file,*pin[:2])
                r.require(s.st_ino==pin[2] and cold.security(file)==pin[5],file)
            delta=pin[6]-r.allocated(file)
            counts.update(compression_checked=1,compression_saving=delta,effective=int(delta>0))
    r.require((counts['paths'],counts['compression_checked'])==(1192,6424),"actions")
    r.require(counts['linked_saving']==json.loads((d/'verify-links.json').read_bytes())['counts']['saved'] and
              counts['compression_saving']==json.loads((d/'verify-compression.json').read_bytes())['counts']['saved'],"bytes")
    summary.update(counts)
    for k,(n,h) in r.raw(root):
        if k in rows:
            continue
        file=root/k
        r.require(file.stat().st_size==n,k)
        if deep:
            r.check(file,n,h,False)
        summary.update(kept=1,kept_bytes=n)
    r.require(summary["kept"]==49813,"count")
    summary.update(indexed_batches=len(history['groups']),recovery_allocation=r.allocated(d/'recovery.zip'))
    summary['gross_freed']=summary['release_allocation']+counts['linked_saving']+counts['compression_saving']
    summary['receipt_folder_allocation']=sum(r.allocated(f) for f in d.iterdir() if f.is_file())
    summary['net_freed']=summary['gross_freed']-summary['receipt_folder_allocation']
    return dict(verified_content=deep,counts=dict(summary))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("receipt_folder",type=Path)
    parser.add_argument("--deep",action="store_true")
    args=parser.parse_args()
    print(json.dumps(audit(args.receipt_folder,args.deep),sort_keys=True))
