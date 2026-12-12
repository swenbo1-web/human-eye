"""Read the public registration and release the precommitted input only after the development lock."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base106 import *


def restricted(d,task):
    put(d/'TASK.json',task)
    entry=HERE/'render106.py'
    cmd=[str(BLENDER),'-b','--factory-startup','--disable-autoexec','-t','8','--python-exit-code','13',
         '-P',str(entry),'--',str(d)]
    put(d/'SPAWN.json',dict(args=cmd,script=pin(entry),input=pin(d/'TASK.json'),
         helper=[pin(q) for q in (HERE/'base106.py',Path(__file__),PRIOR/'common105.py',PRIOR/'release105.py',
                                 PRIOR/'scenarios105.py',PRIOR.parents[1]/'m6_plugin_skin_appearance_layer_094/fixture/prepare094.py')]))
    begin=time.perf_counter_ns()
    with (d/'CONSOLE.log').open('xb') as log:
        p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,cwd=d,creationflags=subprocess.CREATE_NO_WINDOW,
                env=dict(os.environ,BLENDER_USER_CONFIG=str(d/'config'),TEMP=str(d),TMP=str(d)))
        try: p.wait(600)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    print(put(d/'EXIT.json',dict(exit=p.returncode,pid=p.pid,elapsed_ns=time.perf_counter_ns()-begin)))
    if p.returncode:
        print((d/'CONSOLE.log').read_text(errors='replace')[-1600:])
        raise SystemExit(p.returncode)


def bind(d,old,template,meta):
    from PIL import Image
    stage=read(d/'STAGED.json')
    directory=Path(stage['blend']['path']).parent
    archive=directory/'archive'
    archive.mkdir()
    entry=deepcopy(old)
    reg=entry['colour_source']['reference']
    reg0=read(check(reg['registration']))
    assert reg0['kind']=='same_surface_photo_pair_v1' and all(reg0['matching_context'].values())
    assert reg0['input_sha256']==old['blend']['sha256']
    assert reg0['historical_native_sha256']==reg['native']['sha256'] and reg0['current_native_sha256']==old['native']['sha256']
    assert old['native_signatures']==stage['observed'] and stage['original_context']==stage['reopened_context']
    assert all(reg0[k]==entry[k] for k in ('frame','uv_map','object_name','material_slot'))
    data=deepcopy(reg0)
    entry['blend']=stage['blend']
    data['input_sha256']=stage['blend']['sha256']
    entry['native']=copy(old['native'],directory/'NATIVE.npz')
    entry['studio']=copy(old['studio'],directory/'STUDIO.json')
    entry['colour_source']['current']=dict(image=stage['texture'],packed_sha256=stage['texture']['sha256'])
    historical=copy(reg['native'],archive/'NATIVE.npz')
    reg['native']=short(historical)
    with np.load(check(entry['native']),allow_pickle=False) as a,np.load(check(historical),allow_pickle=False) as b:
        assert set(a.files)==set(b.files)=={'points','faces','world','lighting','uv','materials','normals','texel_interpolation'}
        assert all(np.array_equal(a[k],b[k]) for k in a.files)
    gallery=read(check(old['source_gallery']))
    current=gallery['cases']['artec']['sources']['current']
    hist=gallery['cases']['artec']['sources']['historical']
    rows=[]
    measurements={}
    for v in VIEWS:
        image=stage['pictures'][v]
        assert image['file']['path'].startswith(str(d))
        assert camera(image)==camera(old['views'][v])==data['views'][v]['camera']==reg['photos'][v]['camera']
        assert data['views'][v]['current_sha256']==old['views'][v]['file']['sha256']
        assert data['views'][v]['history_sha256']==reg['photos'][v]['file']['sha256']
        fresh=photo(image['file'],directory/(v+'.png'),rows)
        original=copy(reg['photos'][v]['file'],archive/(v+'.png'))
        reg['photos'][v]['file']=short(original)
        hist['views'][v]['file']=original
        entry['views'][v].update(file=fresh,elapsed_ns=image['elapsed_ns'],
             image_ref='reference-image:'+sha(json.dumps(['current',v,fresh['sha256']],separators=(',',':')).encode()))
        data['views'][v]['current_sha256']=fresh['sha256']
        def pixels(row):
            with Image.open(check(row)) as handle:
                assert handle.mode=='RGB' and handle.size==(1440,1440)
                return np.asarray(handle)
        actual=pixels(fresh)
        assert np.array_equal(actual,pixels(image['file']))
        measurements[v]=dict(new_rgb_sha=sha(actual.tobytes()),old_photo_bytes_preserved=True,
             changed_vs_base_image=int((actual!=pixels(old['views'][v]['file'])).any(2).sum()))
    pair=put(directory/'PAIR.json',data)
    reg['registration']=short(pair)
    current.update(source=entry['blend'],native=entry['native'],views=entry['views'],
                   appearance_sha256=sha(json.dumps([entry['native_signatures'],stage['texture']['sha256'],'Linear'],sort_keys=True).encode()))
    hist.update(source=pair,native=historical,appearance_sha256=sha(json.dumps(reg['photos'],sort_keys=True).encode()))
    entry['source_gallery']=put(directory/'GALLERY.json',gallery)
    raw=check(stage['blend']).read_bytes()
    assert raw.count(check(stage['texture']).read_bytes())==1 and raw.count(b'\x89PNG\r\n\x1a\n')==1
    assert b'M6-PLUGIN' not in raw
    def pins(item):
        if type(item) is dict:
            if 'path' in item:
                yield check(item)
            for child in item.values(): yield from pins(child)
        elif type(item) is list:
            for child in item: yield from pins(child)
    files={p for p in directory.rglob('*') if p.is_file()}
    assert files==set(pins(entry))|set(pins(gallery))
    for p in sorted(files):
        assert p.stat().st_nlink==1 and not p.is_symlink()
        payload=p.read_bytes().lower()
        assert not any(t in payload for t in (b'vault',b'healthy',b'm6-plugin-linear-colour',
            b'm6-plugin-photo-colour-reference',b'private_score',b'controls_pending',b'm6-plugin-held-out',b'rule.json'))
    put(d/'PUBLISH_CHECK.json',dict(frozen=meta,original_registration=old['colour_source']['reference']['registration'],
        original_camera_preserved=True,material_context_equal=True,old_photo_pin_and_native_equal=True,
        photos=rows,comparisons=measurements,physical_files=[pin(p) for p in sorted(files)],issued_unix_ns=time.time_ns()))
    return {**template[0],template[1]:{template[2]:entry}}


def issue(label):
    approved=read(VAULT/'AUTHORIZED.json')
    lock=read(check(approved['development_lock']))
    assert approved['development_outputs_and_product_frozen'] is True
    freeze=read(check(approved['preparation']))
    assert freeze['unix_ns']<approved['unix_ns']
    for row in freeze['files']: check(row)
    held=read(check(freeze['input']))
    group=held['key']
    prior=read(check(read(check(freeze['rule']))['basis']))
    name='box' if group=='cases' else 'lee_box'
    source=prior[group]['texture']
    d=VAULT/label
    d.mkdir()
    asset=copy(freeze['prepared'],OUT/label/'session'/'TEXTURE.png')
    public={k:v for k,v in source.items() if k not in ('colour_source','source_gallery','studio')}
    public['colour_source']=dict(current=source['colour_source']['current'])
    restricted(d,dict(current=public,texture=asset))
    data=bind(d,source,({name:prior[name]},group,'texture'),pin(VAULT/'AUTHORIZED.json'))
    print(put(OUT/'NEW.json',data))


if __name__=='__main__':
    issue(sys.argv[1])
