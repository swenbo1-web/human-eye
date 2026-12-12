"""108 isolated release driver using the frozen 106 preparation and comparison functions."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
SCRIPT=Path(__file__).resolve()
PREV=SCRIPT.parents[2]/"m6_plugin_coherent_photo_colour_106/source"
sys.path.insert(0,str(PREV))
import base106,freeze106,publish106,panel106,domain106,verify106
from base106 import *

ROOT=ROOT.with_name('M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108')
VAULT=ROOT/'vault'
OUT=ROOT/'source'
for m in (common105, release105, scenarios105, base106, freeze106, publish106, panel106, domain106, verify106):
    m.ROOT=ROOT
    m.VAULT=VAULT
    m.OUT=OUT

def scripts():
    files=[SCRIPT, SCRIPT.with_name('render106.py'),
           *[PREV/f for f in ('base106.py','freeze106.py','domain106.py','panel106.py','publish106.py','render106.py','verify106.py')],
           *[PRIOR/f for f in ('common105.py','release105.py','scenarios105.py')],
           PRIOR.parents[1]/'m6_plugin_skin_appearance_layer_094/fixture/prepare094.py']
    return [pin(f) for f in files]

def seal():
    destination=VAULT/'SEALED.json'
    rule=read(VAULT/'RULE.json')
    salt=bytes.fromhex(sha(rule['salt'].encode()))
    sign=[1 if x%2 else -1 for x in salt[:3]]
    assert rule['low']==[(24+x%13)*s for x,s in zip(salt[3:6],sign)]
    assert rule['high']==[(40+x%17)*s for x,s in zip(salt[6:9],sign)]
    if not destination.exists(): freeze106.create()
    dossier=read(destination)
    score=read(check(dossier['score']))
    check(dossier['recipe'])
    with np.load(check(score['indices']),allow_pickle=False) as n:
        xy=n['yx'].astype('int64')
    latest=read(check(read(check(rule['previous']))['score']))
    standard=read(check(rule['public']))
    shifted=read(check(rule['basis']))
    field='box' if rule['key']=='cases' else 'lee_box'
    before,after=standard[field],shifted[field]
    assert before==rule['prior_box']
    assert all(after[axis+'2']-after[axis+'1']==before[axis+'2']-before[axis+'1'] for axis in ('x','y'))
    assert {**standard,field:after}==shifted
    old=read(check(rule['last']))
    oldscore=read(check(old['score']))
    early=read(check(read(check(rule['older']))['score']))
    ring={tuple(p+[dy,dx]) for p in xy for dy in range(-2,3) for dx in range(-2,3)}
    audits=[]
    for entry in [*early.values(),oldscore,latest]:
        if entry['clean']['sha256']!=score['clean']['sha256']: continue
        with np.load(check(entry['indices']),allow_pickle=False) as z:
            overlap=ring.intersection(map(tuple,z['yx']))
        assert not overlap
        audits.append(dict(indices=entry['indices']['sha256'],overlap_including_ring=len(overlap)))
    assert len(audits)>=2
    folder=VAULT/'qualify_001'
    if not (folder/'RAYS.json').exists():
        launch('qualify_001',SCRIPT,'rays')
    assert read(folder/'EXIT.json')['exit']==0
    report=read(folder/'RAYS.json')
    centers=np.array([r['views']['front']['xy'] for r in report['centers']])
    projections=[min(r['projected_center_jacobian_px2'].values()) for r in dossier['rows']]
    assert min(projections)>10
    assert len(centers)==len(xy)
    assert min(report['first_layer_unique_pixels'].values())==len(centers)
    mid=(np.array([after['x1'],after['y1']])+np.array([after['x2'],after['y2']]))*.5
    assert np.abs(centers.mean(0)-mid).max()<1.
    if not (VAULT/'FREEZE.json').exists():
        put(VAULT/'FREEZE.json',dict(
            rule=pin(VAULT/'RULE.json'),input=pin(destination),qualified=pin(folder/'RAYS.json'),
            score=pin(VAULT/'NEW_SCORE.json'),indices=pin(VAULT/'new.npz'),prepared=pin(VAULT/'INPUT.png'),
            base='c4ce663e15f621b1dbb8477d7f9dfcf7ff2a3619',task='98a39a78453cfa8063adbba55e9253c9abcdd4e7',
            files=scripts(),previous=audits,unix_ns=time.time_ns()))
    domain=domain106.measure()
    assert not domain['outside_permission'] and domain['margin_to_front_border_px']>=2
    assert domain['max_area_multiplicity_error']<1.e-6
    if not (VAULT/'DOMAIN.json').exists(): put(VAULT/'DOMAIN.json',domain)
    else: assert domain==read(VAULT/'DOMAIN.json')
    for key,v in read(VAULT/'FREEZE.json').items():
        if type(v) is dict: print(key,v['sha256'])
    print(pin(VAULT/'FREEZE.json'))

def stage(label):
    approval=read(VAULT/'AUTHORIZED.json')
    lock=read(check(approval['development_lock']))
    frozen=read(check(approval['preparation']))
    assert approval['development_outputs_and_product_frozen']
    assert frozen['unix_ns']<lock['frozen_unix_ns']<approval['unix_ns']
    for row in frozen['files']: check(row)
    prepared=read(check(frozen['input']))
    group=prepared['key']
    previous=read(check(read(check(frozen['rule']))['basis']))
    name='box' if group=='cases' else 'lee_box'
    source=previous[group]['texture']
    d=VAULT/label
    d.mkdir()
    asset=copy(frozen['prepared'],OUT/label/'session'/'TEXTURE.png')
    current={k:v for k,v in source.items() if k not in ('colour_source','source_gallery','studio')}
    current['colour_source']=dict(current=source['colour_source']['current'])
    publish106.HERE=SCRIPT.parent
    def bound_pin(p):
        return pin(PREV/'base106.py' if p==SCRIPT.parent/'base106.py' else p)
    publish106.pin=bound_pin
    publish106.restricted(d,dict(current=current,texture=asset))
    data=publish106.bind(d,source,({name:previous[name]},group,'texture'),pin(VAULT/'AUTHORIZED.json'))
    print(put(OUT/'NEW.json',data))

def check_issued(label):
    evidence=verify106.audit(label,None)
    p=VAULT/'ISSUED_NEW.json'
    if p.exists(): assert read(p)==evidence
    else: put(p,evidence)
    print(pin(p))

if __name__=='__main__':
    if '--' in sys.argv: freeze106.measure(Path(sys.argv[-2]))
    elif sys.argv[1]=='freeze': seal()
    elif sys.argv[1]=='publish': stage(sys.argv[2])
    elif sys.argv[1]=='verify': check_issued(sys.argv[2])
