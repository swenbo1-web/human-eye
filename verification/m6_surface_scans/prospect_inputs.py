"""Prospective single-intent trial P. The only new inputs are the public CC0 records.

The geometry and observation backend are the versions used by the prior M series.
This process has no open scenes at entry. Only this source list and seed change.
"""
from pathlib import Path
from collections import Counter
import sys,time,secrets
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,BASE,pin,verify,read,save,loaded,need,sources_lock,verify_sources,ensure_isolated
import museum_inputs as im
import museum_resume as resume
import validation_run as va
import pack
import intake

TOTAL=22
SEED=241221
TAGS=('base','split','smooth')


def rows():
    registry=read(HERE/'prospect_records.json')
    raw=read(HERE/'prospect_final.json')
    need(len(raw)==len(registry['inputs'])==TOTAL and registry['filter']=='CC0')
    need(len({r['id']for r in raw})==len({r['name']for r in raw})==TOTAL)
    for r,entry in zip(raw,registry['inputs'],strict=True):
        need(all(r[i]==v for i,v in entry.items()))
        need(r['name'].replace('_','').isalnum()and 'CC0'in r['listing'])
        if 'sha256'in r:
            prefix='https://3d-api.si.edu/content/document/3d_package:'+entry['id']+'/'
            need(r['url'].startswith(prefix)and r['url'].endswith('-1024-low.glb'))
    return {r['name']:r for r in raw}


def tools():
    files=im.prior.code()
    files.update(sources_lock([HERE/'prospect_records.json',HERE/'prospect_final.json']))
    return files


def freeze(root):
    out=root/'prospect'
    out.mkdir()
    bag=out/'validation'
    bag.mkdir()
    items=rows()
    paths={}
    assets=root/'prospect_assets'
    need(pin(HERE/'prospect_final.json')['sha256']==pin(assets/'prospect_final.json')['sha256'])
    need((HERE/'PROSPECT.md').is_file())
    for name,q in items.items():
        if 'sha256'in q:
            z=pin(assets/(name+'.glb'))
            need(z['sha256']==q['sha256']and z['bytes']==q['bytes'])
            paths[name]=z
    need(len(paths)==15)
    version=pin(root/'runtime/DEPLOY.json')
    need(loaded(version)['base']==BASE)
    for item in ('installation','blender','package'):
        verify(loaded(version)[item])
    private=save(out/'PRIVATE.json',dict(randomness=secrets.token_hex(32),generation=1))
    return save(bag/'SELECTION_LOCK.json',dict(files=tools(),assets=paths,order=list(items),
                time_ns=time.time_ns(),cases=TOTAL*3,planned=TOTAL*9,seed=SEED,
                secret_sha256=private['sha256'],runtime=version))


def codes(n):
    return [f'P{site}{n%10}{n//10}v'for site in (1,2,3)]


class SourceLayout:
    """Map the M sample reader's two fixed names to a disjoint tree, never to the M tree."""
    def __init__(self,root):
        self.root=root

    def __truediv__(self,word):
        return self.root/{'museum/validation':'prospect/validation','museum_assets':'prospect_assets'}[word]


def sample(root,sha):
    im.TOTAL,im.SEED,im.rows,im.codes=TOTAL,SEED,rows,codes
    selected=im.selection(SourceLayout(root),sha)
    print('sites',selected,flush=True)
    return im.prior.record(root/'prospect',selected['sha256'])


def collect(raw,key,where,scenes):
    b=va.location(raw)
    if (b/'workspace/PROFILE.json').is_file()and (b/'workspace/REGION.json').is_file()and (
         read(b/'workspace/PROFILE.json').get('reason')=='m6_read_refused' and
         read(b/'workspace/REGION.json')['calls']['m6']==2):
        slot=loaded(raw)
        need(slot['stage']=='closed')
        wire=resume.first_stop(b,slot['receipts']['base'])
        q=dict(status='no_profile',origin=raw,wire=wire)
    else:
        q=va.fixed_refs(raw,where,key)
    entries=[]
    if q['status']=='issued':
        view,_,at=va.reopen(raw)
        for t in TAGS:
            note=q['inputs'][t]
            if note['status']!='candidate':
                continue
            j=va.get_job(note,at)
            need(np.array_equal(j.xyz,view.world)and np.array_equal(j.tri,view.faces))
            if key not in scenes:
                scenes[key]=pack.surface(j,dict(case=key))
            pack.add_target(scenes[key],t,j,note['request'])
            entries.append(key+'-'+t)
    return dict(intake=q,eligible=entries)


def register(root,digest,sub='intake_001'):
    path=root/'prospect'
    out=path/sub
    out.mkdir()
    measured=pin(path/'validation/trial01/MEASURED.json')
    need(measured['sha256']==digest)
    r=loaded(measured)
    experiment=loaded(r['lock'])
    sites=loaded(experiment['assignment'])
    frozen=loaded(sites['lock'])
    verify_sources(frozen['files'])
    verify_sources(experiment['files'])
    need(len(r['cases'])==len(sites['order'])==TOTAL*3)
    need(sites['order']==[k for i in range(1,TOTAL+1)for k in codes(i)])
    intake.install(loaded(frozen['runtime']))
    lock=save(out/'LOCK.json',dict(files=tools(),measured=measured,started_ns=time.time_ns()))
    mapped={}
    worlds={}
    order=[]
    overview={}
    count=Counter()
    for name in sites['order']:
        start=time.perf_counter()
        ref=r['cases'][name]
        obj=collect(ref,name,out,worlds)
        q=obj['intake']
        order.extend(obj['eligible'])
        mapped[name]=save(out/(name+'.json'),dict(obj,seconds=time.perf_counter()-start))
        wire=pack.subset(q.get('wire',{}),'calls','reason','unchanged','writes','entered_scope','elapsed_s')
        overview[name]=dict(status=q['status'],stage=loaded(ref)['stage'],wire=wire,
                   entries={t:pack.subset(v,'status','reason')for t,v in q.get('inputs',{}).items()})
        count[q['status']]+=1
        print(name,q['status'],obj['eligible'],flush=True)
    verify_sources(loaded(lock)['files'])
    signed=save(out/'REGISTERED.json',dict(lock=lock,selected=order,cases=mapped,stats=count))
    pack.export(out/'prospect.json.gz',dict(schema=1,units='metres',source=signed['sha256'],
        measurements=measured['sha256'],statuses=overview,ordered=order,worlds=worlds))
    return dict(cases=dict(count),size=len(order),registry=signed,charts=pin(out/'prospect.json.gz'))


if __name__=='__main__':
    ensure_isolated()
    command,where,*args=sys.argv[1:]
    print({'freeze':freeze,'sample':sample,'register':register}[command](Path(where).resolve(strict=True),*args))
