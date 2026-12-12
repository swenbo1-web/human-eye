"""Private archive check. No image reconstruction or scoring."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from publish106 import *


def all_pins(obj):
    if type(obj) is dict:
        if 'path' in obj:
            yield check(obj)
        else:
            for value in obj.values(): yield from all_pins(value)
    if type(obj) is list:
        for value in obj: yield from all_pins(value)


def verify(release,manifest):
    from PIL import Image
    directory=VAULT/release
    evidence=read(directory/'PUBLISH_CHECK.json')
    registration=read(OUT/manifest)
    group,=[k for k in registration if k in ('cases','lee')]
    role='foreground' if manifest.startswith('CONTROL') else 'texture'
    current=registration[group][role]
    case=OUT/release/'session'
    pair=read(check(current['colour_source']['reference']['registration']))
    gallery=read(check(current['source_gallery']))
    registered={q for q in all_pins(current)}|set(all_pins(gallery))
    assert {p for p in case.rglob('*') if p.is_file()}==registered
    assert set(all_pins(evidence['physical_files']))==registered
    assert pair['input_sha256']==current['blend']['sha256'] and all(pair['matching_context'].values())
    packed=check(current['colour_source']['current']['image']).read_bytes()
    native=check(current['blend']).read_bytes()
    assert native.count(packed)==1 and native.count(b'\x89PNG\r\n\x1a\n')==1
    assert all(p.stat().st_nlink==1 and p.is_relative_to(case) and not p.is_symlink() for p in registered)
    for p in registered:
        if p.suffix not in ('.blend','.json','.png'): continue
        lower=p.read_bytes().lower()
        assert not any(term in lower for term in (b'healthy',b'vault',b'private_score',b'held-out',b'score.json',b'linear-colour-support',b'photo-colour-reference'))
    stage=read(directory/'STAGED.json')
    assert stage['reopened_context']==stage['original_context'] and stage['no_external_images']
    assert stage['packed_files']==['//TEXTURE.png']
    request=read(directory/'TASK.json')
    prior=read(check(evidence['original_registration']))
    prefix=Path(request['current']['blend']['path']).parent
    allowed={prefix/'INPUT.blend',prefix/'NATIVE.npz'}
    for name in stage['observed_python_reads_under_runs']:
        p=Path(name)
        assert p.is_relative_to(case) or p.is_relative_to(directory) or p in allowed
    for view in VIEWS:
        old=check(current['colour_source']['reference']['photos'][view]['file'])
        new=check(current['views'][view]['file'])
        assert pin(old)['sha256']==pair['views'][view]['history_sha256']==prior['views'][view]['history_sha256']
        assert pin(new)['sha256']==pair['views'][view]['current_sha256']
        raw=check(stage['pictures'][view]['file'])
        assert new.read_bytes()[8:]==b''.join(b for b in blocks(raw.read_bytes()) if not (b[4:8] in (b'tEXt',b'iTXt',b'zTXt') and b[8:].startswith(b'File\0')))
        for p in (old,new):
            with Image.open(p) as im:
                assert im.mode=='RGB' and im.size==(1440,1440) and 'File' not in im.info
        assert np.array_equal(np.array(Image.open(new)),np.array(Image.open(raw)))
    if role=='foreground':
        plan=read(VAULT/'CONTROL_PLAN.json')
        assert min(plan['seed_clearance_px'].values())>=1/64
        assert stage['rays']['after']==stage['rays']['cold']
        assert stage['rays']['cold']['sample']['front']['first']=='Foreground card'
        for ray in stage['rays']['cold']['center'].values():
            assert ray['first']==current['object_name']
    else:
        assert current['colour_source']['current']['image']['sha256']==read(VAULT/'FREEZE.json')['prepared']['sha256']
    return dict(runtime=pin(OUT/manifest),proof=pin(directory/'PUBLISH_CHECK.json'),scene=pin(directory/'STAGED.json'),
        observations=stage['observed_python_reads_under_runs'],visible_files=len(registered),
        comparison=evidence['comparisons'],process=read(directory/'EXIT.json'))


def audit(new_id,control_id):
    approval=read(VAULT/'AUTHORIZED.json')
    frozen=read(check(approval['preparation']))
    lock=read(check(approval['development_lock']))
    assert lock and approval['unix_ns']>frozen['unix_ns']
    assert approval['unix_ns']<(OUT/'NEW.json').stat().st_mtime_ns
    for record in frozen['files']: check(record)
    deliveries=dict(new=verify(new_id,'NEW.json'))
    if control_id: deliveries['control']=verify(control_id,'CONTROL_EXTRA.json')
    return dict(freeze=approval['preparation'],locked=approval['development_lock'],authority=pin(VAULT/'AUTHORIZED.json'),
                deliveries=deliveries,eligibility=pin(check(frozen['qualified'])))


if __name__=='__main__':
    import argparse
    args=argparse.ArgumentParser()
    args.add_argument('new')
    args.add_argument('--control')
    args.add_argument('--issue',action='store_true')
    cfg=args.parse_args()
    result=audit(cfg.new,cfg.control)
    dest=VAULT/('ISSUED_BOTH.json' if cfg.control else 'ISSUED_NEW.json')
    if cfg.issue: print(put(dest,result))
    else:
        assert read(dest)==result
        print(pin(dest))
