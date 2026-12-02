"""Condense the separate scan attribution passes, with exact parity and continuation checks."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    files={}
    def load(name):
        raw=(args.directory/name).read_bytes()
        files[name]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    profiles={k:load(name) for k,name in [('base','profile.json'),('candidate','candidate-profile.json')]}
    resumes={k:load(k+'-resume.json') for k in profiles}
    if any(profiles[k]['source']!=resumes[k]['source'] for k in profiles):
        raise ValueError('source binding')
    if resumes['base']['cases']!=resumes['candidate']['cases']:
        raise ValueError('partial, continuation or charged checkpoint sequence changed')
    index=profiles['base']['archive_sha256']
    if not all(p['archive_sha256']==index for p in [*profiles.values(),*resumes.values()]):
        raise ValueError('input identity')
    result=dict(sources={k:v['source'] for k,v in profiles.items()}, archive_index_sha256=index,
                raw=files, cases={})
    for case,windows in profiles['base']['cases'].items():
        def get(arm,i,mode):
            return next(x for x in profiles[arm]['cases'][case][i]['rows'] if x['mode']==mode)
        cls={}
        sigs=[]
        for i in range(len(windows)):
            a,b=[get(k,i,'parity')['pair_signatures'] for k in profiles]
            if a!=b:
                raise ValueError('per-pair exact result, charge or checkpoint mismatch')
            sigs.append(dict(count=len(a),sha256=digest(a)))
        for name in get('base',0,'plain')['classes']:
            cls[name]={}
            for arm in profiles:
                def grouped(mode):
                    return [get(arm,i,mode)['classes'][name] for i in range(len(windows))]
                plain=grouped('plain')
                d=dict(pairs=plain[0]['pairs'],routes=plain[0]['routes'],counts=plain[0]['counts'],
                       class_ns_by_window=[r['ns'] for r in plain],
                       class_median_ms=median(r['ns'] for r in plain)/1e6)
                for mode in ('coarse','narrow'):
                    rows=grouped(mode)
                    labels=sorted({key for row in rows for key in row['calls']})
                    d[mode]={key:dict(median_ms=median(row['phases_ns'].get(key,0) for row in rows)/1e6,
                                      calls_per_window=[row['calls'].get(key,0) for row in rows]) for key in labels}
                cls[name][arm]=d
        result['cases'][case]=dict(classes=cls,window_exact_pair_digests=sigs,
                                   resume=resumes['base']['cases'][case])
    args.output.write_bytes((json.dumps(result,indent=2,allow_nan=False)+'\n').encode())


if __name__=='__main__':
    main()
