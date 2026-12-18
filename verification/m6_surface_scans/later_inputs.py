"""Held-out X sample. Same P current-source and domain admission."""
from pathlib import Path
import secrets,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,BASE,need,pin,loaded,read,verify,ensure_isolated,save,sources_lock
import prospect_inputs as pp

TOTAL=36
SEED=241222


def rows():
    registry=read(HERE/'later_records.json')
    raw=read(HERE/'later_final.json')
    need(len(raw)==len(registry['inputs'])==TOTAL and registry['filter']=='CC0')
    need(len({r['id']for r in raw})==len({r['name']for r in raw})==TOTAL)
    for r,entry in zip(raw,registry['inputs'],strict=True):
        need(all(r[i]==v for i,v in entry.items()))
        need(r['name'].replace('_','').isalnum()and 'CC0'in r['listing'])
        if 'sha256'in r:
            prefix='https://3d-api.si.edu/content/document/3d_package:'+r['id']+'/'
            need(r['url'].startswith(prefix)and r['url'].endswith(('-1024-low.glb','-100k-1024.glb')))
    return {r['name']:r for r in raw}


def tools():
    pack=pp.im.prior.code()
    pack.update(sources_lock([HERE/'later_records.json',HERE/'later_final.json']))
    return pack


def freeze(root):
    need(root.name=='x'and(root.parent/'later_assets').is_dir())
    out=root/'prospect'
    out.mkdir()
    bag=out/'validation'
    bag.mkdir()
    items=rows()
    inputs={}
    assets=root.parent/'later_assets'
    need(pin(HERE/'later_final.json')['sha256']==pin(assets/'later_final.json')['sha256'])
    need((HERE/'LATER.md').is_file())
    for name,q in items.items():
        if 'sha256'in q:
            z=pin(assets/(name+'.glb'))
            need(z['sha256']==q['sha256']and z['bytes']==q['bytes'])
            inputs[name]=z
    (root/'runtime').mkdir()
    for rel in ('runtime/DEPLOY.json','FORMULA.json'):
        with (root/rel).open('xb')as f:
            f.write((root.parent/rel).read_bytes())
    version=pin(root/'runtime/DEPLOY.json')
    need(loaded(version)['base']==BASE)
    for item in ('installation','blender','package'):
        verify(loaded(version)[item])
    private=save(out/'PRIVATE.json',dict(randomness=secrets.token_hex(32),generation=1))
    return save(bag/'SELECTION_LOCK.json',dict(files=tools(),assets=inputs,order=list(items),
                time_ns=time.time_ns(),cases=TOTAL*3,planned=TOTAL*9,seed=SEED,
                secret_sha256=private['sha256'],runtime=version))


def codes(n):
    return [f'X{site}{n%10}{n//10}v'for site in (1,2,3)]


class Layout(pp.SourceLayout):
    def __truediv__(self,word):
        if word=='museum_assets':
            return self.root.parent/'later_assets'
        return super().__truediv__(word)


def use():
    pp.rows,pp.codes,pp.TOTAL,pp.SEED=rows,codes,TOTAL,SEED
    pp.tools,pp.SourceLayout=tools,Layout


if __name__=='__main__':
    ensure_isolated()
    use()
    command,where,*args=sys.argv[1:]
    root=Path(where).resolve(strict=True)
    if command=='freeze':
        root=root/'x'
        root.mkdir()
    print({'freeze':freeze,'sample':pp.sample,'register':pp.register}[command](root,*args))
