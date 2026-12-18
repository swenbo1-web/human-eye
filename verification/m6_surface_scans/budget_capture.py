"""Export small records, omitting machine paths, host logs, and source assets."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,HERE,loaded,verify,verify_sources,pin
import budget_owner as own
import pack


def collect(root,folder,digest):
    need(folder.parent==root and folder.name.startswith('last_budget_'))
    p=pin(folder/'CLOSED.json')
    need(p['sha256']==digest)
    v=loaded(p)
    meta=loaded(v['plan'])
    verify_sources(meta['methods'])
    book=loaded(v['created'])
    src=own.lamp_owner.receipt(root)
    book['actual']=src
    book['wrong_state']=dict(src,stamps=book['changed']['stamps'])
    need(len(v['receipts'])==len(meta['tasks'])==67)
    records=[]
    for task,pr in zip(meta['tasks'],v['receipts'],strict=True):
        entry=loaded(pr)
        tx=loaded(entry['request'])
        name,i=task
        need(tx['reference']==book[name]and tx['position']==i and tx['calibration']==v['plan'])
        verify(book[name]['file'])
        msg=loaded(entry['signal'])
        claim=entry['decision']
        h=loaded(entry['audit'])
        need(h['current']==book[name]['file']['sha256'])
        need(h['calibration']==v['plan']['sha256']and h['outcome']==entry['signal']['sha256'])
        need(h['state']==(src if name=='wrong_state'else book[name])['stamps'])
        need(claim['code']==entry['host']['returncode']==0)
        need(b'Blender quit'in verify(entry['host']['log']).read_bytes())
        need(claim['binding']['request']==tx['request'])
        records.append(dict(label=name,i=i,signal=msg,bytes=entry['signal']['bytes'],receipt=pr['sha256'],
                      private=h,decision={k:w for k,w in claim.items()if k!='pid'}))
    out=folder/'last_cases.json.gz'
    pack.export(out,dict(schema=1,units='metres',source=digest,prior=meta['prior'],plan=v['plan']['sha256'],
                         options=meta['items'],records=records,seconds=v['elapsed_s']))
    return pin(out)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(collect(q,(q/sys.argv[2]).resolve(),sys.argv[3]))
