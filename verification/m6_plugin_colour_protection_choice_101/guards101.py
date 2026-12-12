"""Exercise parser boundaries and immutable filenames on private copies of real gallery bytes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import types
import shutil

from intake101 import HERE, ROOT, A, EXTRA, read, save, pin


def expect_rejection(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError as ex:
        return str(ex)
    raise AssertionError('unexpected success')


def run():
    product = HERE.parents[1] / 'human_eye_plugin'
    pkg = types.ModuleType('candidate')
    pkg.__path__ = [str(product)]
    sys.modules[pkg.__name__] = pkg
    from candidate.local_refine_appearance_config import request
    from candidate.local_refine_originals import _publish
    directory = ROOT/'engineering/b_p1_001/texture'
    gallery = read(directory/'GALLERY.json')['value']
    forecast = read(directory/'FORECAST.json')['value']
    accepted, rejected = {}, {}
    args = forecast['next_requests']['try_colour']
    session = args['session_id']
    legacy = {k:v for k,v in args.items() if k != 'protection'}
    for name, spec in [('old',legacy), ('material',args), ('strict',forecast['next_requests']['check_strict'])]:
        assert request(spec,session,session) == spec
        accepted[name] = spec
    old = read(ROOT/'intake/BASELINE.json')['original_effect']
    for name, record in old.items():
        arg = record['rows'][-1]['actual_arguments']
        assert request(arg,arg['session_id'],arg['session_id']) == arg
        accepted[name] = arg
    for name, spec in [
        ('cross_session', {**args,'session_id':'other'}),
        ('bad_case',{**args,'protection':'EXACT_PHOTO'}),
        ('space',{**args,'protection':'exact_photo '}),
        ('number',{**args,'protection':1}),
        ('boolean',{**args,'protection':False}),
        ('null',{**args,'protection':None}),
        ('list',{**args,'protection':['material_and_improvement']}),
        ('conflict',{**args,'preserve_outside_photo_pixels':True}),
        ('assess_override',{**accepted['s01'],'session_id':session,'protection':'material_and_improvement'}),
        ('no_selection', {'op':'assess_skin_appearance','protection':'exact_photo'})]:
        rejected[name] = expect_rejection(request,spec,session,session)
    plan = read(ROOT/'consumer/INPUT_FROZEN.json')['manifest']
    assert plan['prompts'] == [old['s01']['original_user'],old['s02']['original_user'],old['s01']['original_user']+EXTRA]
    assert plan['model'] == 'gpt-5.6-sol' and plan['effort'] == 'medium'
    g = gallery['originals_delivery']['files']
    a, b = g[0],g[1]
    assert a['sha256'] != b['sha256']
    # Copies only. Do not link into or modify the real retained delivery.
    with TemporaryDirectory(dir=ROOT/'intake') as tmp:
        base = Path(tmp).resolve()
        source = Path(shutil.copyfile(a['path'], base/'a.png')).resolve(strict=True)
        other = Path(shutil.copyfile(b['path'], base/'b.png')).resolve(strict=True)
        def publish(draft, frame, path, short=True):
            return _publish(base, draft, frame, path, label='front',use_frame_role=True,short_role=short)
        observed = gallery['image_binding']
        first = publish(observed, a, source)
        assert Path(first['path']).name == 'front.png' and first['publication'] == 'written'
        assert publish(observed, a, source)['publication'] == 'reused'
        collision = expect_rejection(publish, observed, {**b,'role':'front'}, other)
        intact = pin(Path(first['path']))['sha256']
        assert intact == a['sha256']
        different = publish(forecast['surround_image_binding'],{**b,'role':'front'}, other)
        assert first['path'] != different['path'] and pin(Path(different['path']))['sha256'] == b['sha256']
        prior = Path(publish(observed, a, source, False)['path']).name
        assert prior == 'front-' + a['sha256'][:24] + '.png'
    return {'baseline':A,'private_scratch_removed':not base.exists(), 'actual_inputs':g,
            'reopen_after_conflict':intact, 'same_location_conflict':collision,
            'different_source_new_location':different['sha256'],'legacy_name':prior,
            'frozen_prompts_equal':True,'parser_only':{'unchanged':accepted,'rejected':rejected}}


if __name__ == '__main__':
    save(run(), 'CLIENT_GUARDS.json')
