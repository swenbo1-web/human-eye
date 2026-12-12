"""Pure runtime registration. No legacy eye registration or hidden appearance source is loaded."""
from copy import deepcopy
from pathlib import Path
import json
import sys
from PIL import Image

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_linear_colour_support_104'/'engineering'))
from stage104 import ROOT as LAST, BOXES, read, pin, put, Calls, scene_read, colour, ensure, host, old, legacy

ROOT=LAST.with_name('M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105')
PUBLIC=ROOT/'source/PUBLIC_002.json'
CONTROL=PUBLIC.with_name('CONTROLS.json')
EXTRA=PUBLIC.with_name('CONTROL_EXTRA.json')
HOLDOUT=PUBLIC.with_name('HOLDOUT.json')
ENG=ROOT/'engineering'
COMPLETE=ENG/'full_reference/PUBLIC.json'
A='709826eadde712f6d6e927b5d9ac8aee2675c096'


def lane(source):
    # The older helper fetched an unused eye-localizer record from another
    # experiment. Appearance registration needs just frame, units and cameras.
    def photo(view):
        capture=source['views'][view]
        matrix=capture['world_camera']
        position,up,back=([row[axis] for row in matrix[:3]] for axis in (3,1,2))
        return dict(position=position,up=up,back=back,scale=capture['scale'],crop=None,
                    target=[p-direction*.5 for p,direction in zip(position,back,strict=True)])
    visual=dict(views=dict(front=photo('front'),portrait=photo('front'),target_angle=photo('oblique')),
                size=source['views']['front']['full_resolution'][0],coarse_current_scene=True)
    return dict(asset=source['blend'],registration={},visual=visual,source=source,
                automatic=dict(automatic=dict(frame=source['frame'],units_m=source['units_m']),writable=False))


def registered(source):
    ref=deepcopy(source['colour_source']['reference'])
    ensure(set(ref)=={'id','native','photos','trusted_for_restoration','restoration_requested','registration'},
           'Unexpected type of restoration reference')
    ref['photos']={k:dict(file=colour.source_pin(row['file']),
                         camera=row.get('camera') or {p:row[p] for p in colour.CAMERA_FIELDS})
                   for k,row in ref['photos'].items()}
    for name in ('native','registration'):
        ref[name]=colour.source_pin(ref[name])
    return ref


def source_pins(entry):
    if isinstance(entry,dict):
        if 'path' in entry and 'sha256' in entry:
            yield entry
        else:
            for v in entry.values():
                yield from source_pins(v)
    elif isinstance(entry,list):
        for v in entry:
            yield from source_pins(v)


def check_registration(source,settings,*,complete=False):
    root=(COMPLETE.parent if complete else PUBLIC.parent).resolve()
    seen=[]
    for item in [source['blend'],*source_pins(settings)]:
        f=Path(item['path'])
        ensure(f.resolve(strict=True).is_relative_to(root) and not f.is_symlink() and f.stat().st_nlink==1,
               'Outside registered source or shared input')
        key=pin(f)
        ensure(key['sha256']==item['sha256'],'Registered file changed')
        if not complete and f.suffix=='.png':
            with Image.open(f) as view:
                view.load()
                details=repr(view.info).lower()
                ensure(view.format=='PNG' and view.size==(1440,1440) and
                       not any(s in details for s in ('vault','humaneye','d:/','d:\\','.blend')),
                       'PNG has unapproved archive metadata')
        seen.append(key)
    if not complete:
        ensure(not any(w in json.dumps(settings).lower() for w in ('vault','owner_blend','full_reference')),
               'Disallowed reference information')
    return seen


def setup(branch,variant):
    complete=variant=='complete'
    src=COMPLETE if complete else (HOLDOUT if branch=='holdout' else (
        CONTROL if branch not in ('artec','lee') else PUBLIC))
    if branch=='foreground_extra':
        ensure(variant=='photo','Supplementary visibility control only')
        src=EXTRA
    table=read(src)
    group='lee' if branch in ('lee','holdout') else 'cases'
    case='texture' if branch in ('artec','lee','holdout') else branch
    if branch=='foreground_extra':
        case='foreground'
        ensure(table['box']==BOXES['box'],'Different image selection')
    source=table[group][case]
    ensure(source['texel_interpolation']=='Linear','Only current Linear allowed')
    payload=lane(source)
    box=BOXES['lee_box' if group=='lee' else 'box']
    if complete:
        reference=colour.visible_reference(table[group]['healthy'],'same-side-source')
    elif variant=='none':
        reference=None
    else:
        reference=registered(source)
        if variant=='no_permission':
            reference['restoration_requested']=False
        elif variant=='untrusted':
            reference['trusted_for_restoration']=False
        elif variant=='wrong_actor':
            reference=registered(table['cases' if group=='lee' else 'lee']['texture'])
        elif variant=='wrong_photo':
            reference['photos']['front']['file']=colour.source_pin(source['views']['front']['file'])
        elif variant=='missing_view':
            del reference['photos']['oblique']
        elif variant=='wrong_camera':
            reference['photos']['oblique']['camera']=deepcopy(reference['photos']['front']['camera'])
    settings=colour.arm(payload,source,reference)
    if not complete and variant not in ('none','wrong_actor'):
        pair=read(reference['registration']['path'])
        ensure(pair['input_sha256']==payload['asset']['sha256'],'Unexpected registration origin')
    labels=dict(group=group,branch=branch,variant=variant,expected='Linear',
                runtime_pins=check_registration(source,settings,complete=complete))
    return src,case,payload,settings,box,labels


def stage_complete():
    # Run separately; this process only stages the original 104 regressions.
    old_data=read(LAST/'source/PUBLIC.json')
    keys={**BOXES,'cases':{},'lee':{}}
    for group in ('cases','lee'):
        for key in ('texture','healthy'):
            src=old_data[group][key]
            dest=COMPLETE.parent/group/key
            ensure(not dest.exists() and dest.resolve().is_relative_to(COMPLETE.parent.resolve()),
                   'Duplicate regression staging')
            sample=old.old.copy_registration(src,dest)
            for file in (sample['blend'],sample['native'],sample['colour_source']['current']['image'],
                         *(sample['views'][k]['file'] for k in ('front','oblique'))):
                path=Path(file['path'])
                ensure(path.stat().st_nlink==1 and path.resolve().is_relative_to(dest.resolve()) and
                       file['sha256']==pin(path)['sha256'],'Not a fresh complete-registration copy')
            keys[group][key]=sample
    print(put(COMPLETE,keys))


if __name__=='__main__':
    stage_complete()
