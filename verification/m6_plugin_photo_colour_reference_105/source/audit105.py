"""Recheck issued registrations and private provenance without rewriting runtime files."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from release105 import *
from PIL import Image

FORBIDDEN=(b'healthy',b'vault',b'm6-plugin-linear-colour',b'm6-plugin-held-out',
           b'private_score',b'primary_001',b'controls_pending',b'development_001',b'holdout.json')
FIELDS={'points','faces','uv','normals','world','materials','lighting','texel_interpolation'}


def paths(value):
    if type(value) is dict:
        if "path" in value:
            yield check(value)
        for v in value.values():
            yield from paths(v)
    if type(value) is list:
        for v in value:
            yield from paths(v)


def pixels(pin):
    with Image.open(check(pin)) as img:
        return np.array(img.convert('RGB'))


def passport(row):
    initial,final=[check(row[k]) for k in ('source','published')]
    sections=list(blocks(initial.read_bytes()))
    target=list(blocks(final.read_bytes()))
    wanted=[b for b in sections if not (b[4:8] in (b'tEXt',b'iTXt',b'zTXt') and b[8:].startswith(b'File\0'))]
    assert wanted==target
    assert sha(b''.join(v for v in target if v[4:8]==b'IDAT'))==row['idat']
    assert sha(pixels(row['source']).tobytes())==sha(pixels(row['published']).tobytes())==row['rgb']
    return dict(file=row['published'],old=row['source'],removed=len(sections)-len(target),idat=row['idat'],rgb=row['rgb'])


def native(case,group,d,tag,proof):
    here=Path(case['blend']['path']).parent
    manifest=read(check(case['source_gallery']))['cases']['artec']['sources']
    ref=case['colour_source']['reference']
    reg=read(check(ref['registration']))
    assert 'lineage' not in case and set(case['colour_source'])=={'current','reference'}
    assert set(ref)=={'id','native','photos','trusted_for_restoration','restoration_requested','registration'}
    assert reg['kind']=='same_surface_photo_pair_v1' and reg['id']==ref['id']
    assert all(reg[k]==case[k] for k in ('object_name','frame','material_slot','uv_map'))
    assert reg['input_sha256']==case['blend']['sha256']
    assert reg['current_native_sha256']==case['native']['sha256']
    assert reg['historical_native_sha256']==ref['native']['sha256']
    assert set(manifest)=={'current','historical'}
    assert manifest['current']['source']==case['blend']
    assert short(manifest['historical']['source'])==ref['registration']
    assert proof['confirmed']['views']==reg
    assert proof['paths']==['//TEXTURE.png'] and proof['external']==[]
    assert [q for q in proof['single_packed'] if q[0]!='VIEWER']==[['FILE','//TEXTURE.png',True]]
    diffs=[k for k,v in proof['old_context'].items() if v!=proof['current_context'][k]]
    assert diffs==(['illumination'] if tag=='light' else [])
    assert set(diffs)=={k for k,v in reg['matching_context'].items() if not v}
    with np.load(check(case['native']),allow_pickle=False) as n, np.load(check(ref['native']),allow_pickle=False) as archive:
        assert set(n.files)==set(archive.files)==FIELDS
        assert n['texel_interpolation'].item()==archive['texel_interpolation'].item()=='Linear'
        assert {k for k in FIELDS if not np.array_equal(n[k],archive[k])}==({'lighting'} if tag=='light' else set())
    actual=case['colour_source']['current']['image']
    assert actual["sha256"]==case["colour_source"]["current"]["packed_sha256"]==proof["current_texture"]["sha256"]
    raw=check(case['blend']).read_bytes()
    assert raw.count(check(actual).read_bytes())==1
    assert b'M6-PLUGIN' not in raw
    assert raw.count(b'\x89PNG\r\n\x1a\n')==1
    published=set(paths(case))|set(paths(manifest))
    physical={p for p in here.rglob('*') if p.is_file()}
    assert physical==published,(physical-published,published-physical)
    for p in physical:
        assert p.is_relative_to(here) and not p.is_symlink() and p.stat().st_nlink==1
        dat=p.read_bytes().lower()
        assert all(token not in dat for token in FORBIDDEN),p
    photos={}
    for role,stamp in reg['views'].items():
        a=case['views'][role]
        b=ref['photos'][role]
        assert stamp['camera']==camera(a)==b['camera']
        assert stamp['current_sha256']==a['file']['sha256']
        assert stamp['history_sha256']==b['file']['sha256']
        assert manifest['current']['views'][role]['file']==a['file']
        assert short(manifest['historical']['views'][role]['file'])==b['file']
        u,v=pixels(a['file']),pixels(b['file'])
        assert u.shape==v.shape==(1440,1440,3)
        dc=v.astype(int)-u.astype(int)
        photos[role]=dict(nrgb=int((dc!=0).any(2).sum()),net_dn=dc.sum((0,1)).tolist())
        if tag=='healthy': assert not dc.any()
        if tag=='single' and role=='oblique': assert not dc.any()
    return dict(physical_pins=[pin(p) for p in sorted(physical)],photos=photos,context_mismatch=diffs,
                current_pack_count=1,old_externals=0)


def initial_leak():
    prior=read(OUT/'PUBLIC.json')
    leaks=[]
    for dataset in ('cases','lee'):
        case=prior[dataset]['texture']
        for bundle in (case['views'],case['colour_source']['reference']['photos']):
            for role,record in bundle.items():
                p=check(record['file'])
                with Image.open(p) as image:
                    file=image.info['File']
                assert 'M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104' in file
                leaks.append(dict(pin=pin(p),leaked_field="File",contained=file))
        raw=check(case['blend']).read_bytes()
        assert b'CONTROLS_PENDING' in raw
    return dict(never_reuse='development_001 and PUBLIC.json',removed_paths=leaks,stale_internal_filename_tail=True)


def run(held=False):
    checks=dict(first_failure=initial_leak())
    for label,filename in [('development_002','PUBLIC_002.json'),('controls_001','CONTROLS.json')]+([('final_001','HOLDOUT.json')] if held else []):
        d=VAULT/label
        png=read(d/'PNG_AND_PATHS.json')
        assert not png['defects']
        summary=dict(index=pin(OUT/filename),photos=[passport(f) for f in png['photos']],observed={},exit=read(d/'EXIT.json'))
        for group,items in read(OUT/filename).items():
            if group not in ('cases','lee'): continue
            for tag,case in items.items():
                actual=('held' if held and filename=='HOLDOUT.json' else ('artec' if group=='cases' else 'lee')) if tag=='texture' else tag
                proof=read(d/(actual+'_PROOF.json'))
                summary['observed'][actual]=native(case,group,d,actual,proof)
        assert summary['exit']['exit']==0
        checks[label]=summary
    return checks


if __name__=='__main__':
    held='--released' in sys.argv
    p=VAULT/('AFTER_LOCK.json' if held else 'DEVELOPMENT_CHECKS.json')
    report=run(held)
    if '--issue' in sys.argv:
        print(put(p,report))
    else:
        assert report==read(p)
        print(pin(p))
