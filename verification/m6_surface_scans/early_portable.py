"""Condense the three *development* order comparisons. Does not read or score P."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,verify,read,loaded,need,ensure_isolated
import pack
import verify_intent as vi


def condense(folder):
    summary=pin(folder.parent/'INTENT_RECHECK.json')
    need(summary['sha256']=='ec084e0e5ed53ff271787119bfeb8b9b1ccbd922461c56cadaff8b2fa773abce')
    master=loaded(summary)['cases']
    order=sorted(k+'_'+str(s)for k,c in master.items()for s in (0,1)
         if c['complete'][s]['status']=='constructed'and c['prior'][s]['status']!='constructed')
    need(len(order)==36)
    result={k:{}for k in order}
    pins={}
    for d in ('prune_001','prune_002','early_001'):
        gate=pin(folder/d/'RESULTS.json')
        doc=loaded(gate)
        need(set(doc['records'])==set(order))
        pins[d]=gate
        for key,link in doc['records'].items():
            q=loaded(link)
            if d.startswith('prune'):
                audit=q['plan']
                result[key][d]=dict(arm=q['record'],plan=pack.subset(audit,'seconds','ids','chosen'))
            else:
                for stream,spec in q.items():
                    for batch in spec['stages']:
                        batch['record']=loaded(batch.pop('evidence'))
                    result[key][stream]=spec
    out=folder/'early_001/early.json.gz'
    pack.export(out,dict(schema=1,units='metres',source=vi.DIGEST,checks=pins,cases=result))
    return pin(out)


if __name__=='__main__':
    ensure_isolated()
    print(condense(Path(sys.argv[1]).resolve(strict=True)/'museum'))
