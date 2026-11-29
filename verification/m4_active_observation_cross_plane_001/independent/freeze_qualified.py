"""Freeze three additional blind scene pairs before the one bounded remediation run."""
from hashlib import sha256
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
LAST=HERE.parents[2]/'M4-ACTIVE-OBSERVATION-USABILITY-001'/'review/admin'
HERE=HERE/'qualified'
sys.path.insert(0,str(LAST))
from chain_inputs import make_case,prior
GROUPS={
    'u01':(51,-12,.78125,.10546875,'back_fin',False,False,0,None),
    'u02':(-125,9,.796875,.109375,'left_and_back',True,False,2,.33),
    'u03':(131,-7,.75,.08984375,'side_feet',False,True,1,.29)
}
def freeze():
    dest=HERE/'holdout_inputs';dest.mkdir(parents=True,exist_ok=False);truth={};index={}
    for g,spec in GROUPS.items():
        for tail in ('s','w'):
            key=g+tail;sample,meta=make_case(key,spec,tail=='w');truth[key]=meta
            instance_ids=sample['capture']['host_identity']['object_instances']
            seen=set()
            for key_id,instance in instance_ids.items():
                if instance in seen:
                    fresh=next(str(i) for i in range(1,len(instance_ids)+3) if str(i) not in set(instance_ids.values()))
                    instance_ids[key_id]=fresh
                seen.add(instance_ids[key_id])
            assert len(seen)==len(instance_ids)
            for row in sample['capture']['display_snapshot']['objects']:
                row['instance_id']=instance_ids[row['host_id']]
            assert len(instance_ids)==len(set(instance_ids.values()))
            assert all(instance_ids[r['host_id']]==r['instance_id'] for r in sample['capture']['display_snapshot']['objects'])
            prior.rebind(sample)
            raw=prior.g.canonical(sample);(dest/(key+'.json')).write_bytes(raw);index[key]=dict(case=key,sha256=sha256(raw).hexdigest())
    for key,row in prior.read(LAST/'holdout_inputs/INDEX.json').items():
        data=prior.source(key,LAST);raw=prior.g.canonical(data);assert sha256(raw).hexdigest()==row['sha256']
        (dest/(key+'.json')).write_bytes(raw);index[key]=row
        truth[key]=prior.read(LAST/'TRUTH.json')[key]
    assert len(index)==63
    (dest/'INDEX.json').write_bytes(prior.g.canonical(index));(HERE/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    print(len(index),sha256((dest/'INDEX.json').read_bytes()).hexdigest())
def calibrate(site):
    sys.path.insert(0,str(Path(site).resolve(strict=True)))
    import chain_oracle
    chain_oracle.HERE=chain_oracle.patch_oracle.HERE=HERE
    truth=prior.read(HERE/'TRUTH.json')
    rows={k:chain_oracle.optical_check(k,truth) for k in GROUPS}
    prior.write(HERE/'TRANSFER_CALIBRATED.json',rows)
    print([(g,v['fully_closed'],v['checked_frame']['pixels']) for g,v in rows.items()])
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='calibrate':calibrate(sys.argv[2])
    else:prior.run(HERE,sys.argv[1],Path(sys.argv[2]))
