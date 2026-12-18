"""Finish the original 33 row ledger. No solver, score, photo, measurement or new choice."""
import ast
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,loaded,read,verify,save,verify_sources,need,ensure_isolated,ROOT


def close(root):
    parent=root/'validation'
    ledger=parent/'eval01'
    lock=pin(ledger/'LOCK.json')
    mismatch=pin(parent/'resume01/FAILURE.json')
    note=loaded(mismatch)
    need(mismatch['sha256']=='3c648492742f7e5356940a8033374f4db0306082d3014df52c5bff2e92213fc2')
    data=loaded(lock)
    initial=loaded(loaded(loaded(data['raw'])['lock'])['assignment'])
    sealed=loaded(initial['lock'])['files']
    verify_sources(sealed)
    verify_sources(data['frozen'])
    need(set(sealed.items())<=set(data['frozen'].items()))
    extra=set(data['frozen'])-set(sealed)
    need({Path(x).name for x in extra}=={'pack.py','proof_io.py'})
    for f in sealed:
        if not f.endswith('.py'):
            continue
        mod=ast.parse((ROOT/f).read_text(encoding='utf-8-sig'))
        for v in ast.walk(mod):
            if isinstance(v,ast.Import):
                need(not {s.name for s in v.names}&{'pack','proof_io'})
            if isinstance(v,ast.ImportFrom):
                need(v.module not in ('pack','proof_io'))
    need(verify(note['before']).read_bytes()==Path(__file__).with_name('pack.py').read_bytes())
    verify(note['after'])
    rows=note["completed"]
    need(len(rows)==33 and set(rows)==set(initial["order"]))
    for site,p in rows.items():
        entry=loaded(p)
        need(p==pin(ledger/(site+'.json')))
        need(entry["registration"]["origin"]==loaded(data["raw"])["cases"][site])
        need(set(entry["cases"])=={"split","smooth"})
        for arm,q in entry['cases'].items():
            need(q==pin(ledger/(site+'-'+arm+'.json')))
            value=loaded(q)
            if value["status"]=='robust_excluded':
                need(set(value['choice'])>={'A','B','control'})
            if 'keys'in value:
                verify(value['keys'])
    return save(ledger/'DECISIONS.json',dict(lock=lock,sites=rows,interruption=mismatch,closure=pin(__file__)))


if __name__=='__main__':
    ensure_isolated()
    print(close(Path(sys.argv[1]).resolve(strict=True)))
