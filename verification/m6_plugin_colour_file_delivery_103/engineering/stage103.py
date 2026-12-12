"""Copy 101/102 registered full sources and recover the exact two historic ordinary selections."""
import json
from pathlib import Path
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / 'm6_plugin_dense_skin_colour_102/engineering'))
from stock102 import ROOT as AREA102, full_frame, legacy, host, colour, old, read, put, pin, ensure

ROOT = AREA102.with_name('M6-PLUGIN-COLOUR-FILE-DELIVERY-103')
ENG = ROOT/'engineering'
INPUT = ENG/'inputs'
PUBLIC = INPUT/'PUBLIC.json'
CASES = {'artec': (AREA102, '1357e946'), 'lee': (legacy.ROOT, '3b853ceb')}
A = 'd7d28cba91a62028533f7d145571360552fa2724'


def source_pins(case):
    return [case['blend'], case['native'], case['views']['front']['file'],
            case['views']['oblique']['file'], case['colour_source']['current']['image']]


def identity(path):
    path = Path(path)
    stat = path.stat()
    return dict(path=str(path), device=stat.st_dev, inode=stat.st_ino, links=stat.st_nlink)


def isolated(case, local):
    copies = []
    for prior, new in zip(source_pins(case), source_pins(local), strict=True):
        src, dst = Path(prior['path']), Path(new['path'])
        ensure(dst.resolve().is_relative_to(INPUT.resolve()) and not src.samefile(dst) and
               not dst.is_symlink() and dst.stat().st_nlink == 1 and pin(src) == prior and pin(dst) == new
               and prior['sha256'] == new['sha256'], "Not an independent byte copy")
        copies.append(dict(prior=identity(src), independent=identity(dst), sha256=new['sha256'], bytes=new['bytes']))
    return copies


def frozen(folder):
    records = []
    for p in sorted((folder/'service_wire').glob('*/IN.jsonl')):
        for line, entry in enumerate(map(json.loads, p.read_bytes().splitlines()), 1):
            if entry.get('method') != 'tools/call':
                continue
            args = entry['params']['arguments']
            if args.get('op') == colour.ASSESS and 'box' in args:
                records.append(dict(wire=pin(p), line=line, actual_id=entry['id'], selection=args))
    item, = records
    return item


def stage():
    INPUT.mkdir(parents=True, exist_ok=True)
    ensure(INPUT.resolve().is_relative_to(ROOT.resolve()), "Input root redirected")
    data = {}
    evidence = {}
    for family, (root, session) in CASES.items():
        public = root/'engineering/inputs/PUBLIC.json'
        archived = root/'consumer/m001'/session
        armed = read(archived/'ARMED_APP.json')['local_refine']
        prior = read(public)['cases']
        originals = read(archived/'ACTUAL_MODEL_USER_IMAGES.json')['attachments']
        cases, proofs = {}, {}
        for name in ('texture', 'healthy'):
            src = prior[name]
            directory = INPUT/family/name
            ensure(directory.resolve().is_relative_to(INPUT.resolve()), "Source redirected")
            result = old.old.copy_registration(src, directory)
            proofs[name] = isolated(src, result)
            cases[name] = full_frame(result) if family == 'artec' else result
        src = cases['texture']
        selected = frozen(archived)
        lane = host.lee_lane(src)
        target = colour.arm(lane, src, colour.visible_reference(cases['healthy'], 'same-side-source'))
        ensure(armed['visual'] == target['visual'], 'Current cameras/crop differ from historic app')
        for i, view in enumerate(('front','oblique')):
            ensure(src['views'][view]['file']['sha256'] == originals[i]['sha256'] ==
                   armed['skin_appearance']['photos'][view]['file']['sha256'], 'Current originals differ')
        def no_paths(obj):
            if isinstance(obj,dict):
                return {k:no_paths(v) for k,v in obj.items() if k != 'path'}
            if isinstance(obj,list):
                return list(map(no_paths,obj))
            return obj
        ensure(no_paths(armed['skin_appearance']) == no_paths(target['skin_appearance']),
               'Registration or permission drift')
        evidence[family] = dict(original_public=pin(public), original_session=session, actual_arm=pin(archived/'ARMED_APP.json'),
                                original_attachments=pin(archived/'ACTUAL_MODEL_USER_IMAGES.json'),
                                independent_byte_copies=proofs, exact_request=selected)
        data['cases' if family == 'artec' else 'lee'] = cases
        data['box' if family == 'artec' else 'lee_box'] = selected['selection']['box']
    if not PUBLIC.exists():
        put(PUBLIC,data)
    ensure(read(PUBLIC)==data,'Changed copied source')
    manifest = INPUT/'INDEPENDENT.json'
    evidence['public'] = pin(PUBLIC)
    if not manifest.exists():
        put(manifest, evidence)
    ensure(read(manifest) == evidence, 'Source or independent copies changed')
    print(pin(PUBLIC))
    print(pin(manifest))


if __name__=='__main__':
    stage()
