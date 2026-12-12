"""Check the observed channels in each forecast, the trial binding, and the literal links."""
from pathlib import Path
from urllib.parse import unquote
import re
import numpy as np
from PIL import Image

from gallery101 import body_rows
from intake101 import ROOT, read, pin, save, checked


def rgb(frame):
    path = checked(frame)['path']
    with Image.open(path) as image:
        assert image.size == (1440,1440)
        return np.array(image.convert('RGB'),dtype=np.int16)


def channels(proposed, view):
    key = {f['role']:f for f in proposed['originals_delivery']['files']}
    arrays = [rgb(key[view+'_'+k]) for k in ('source','candidate','registered_reference')]
    before, after, ref = arrays
    d0 = abs(before-ref)
    d1 = abs(after-ref)
    change = before != after
    stats = {}
    for sector, measured in proposed['views'][view]['regions'].items():
        if sector not in ('outside_box','whole'):
            continue
        mask = np.ones(before.shape[:2],bool)
        if sector=='outside_box':
            assert proposed['selected_photo_role']==view
            box = proposed['selected_photo_box']
            mask[box['y1']:box['y2'],box['x1']:box['x2']] = False
        altered = mask[:,:,None] & change
        count = lambda a: int(np.count_nonzero(a))
        q = dict(changed_pixels=count(altered.any(axis=2)),changed_channels=count(altered),
                 channels_nearer=count(altered & (d1<d0)),channels_farther=count(altered & (d1>d0)),
                 channels_equidistant=count(altered & (d1==d0)),
                 hit_previously_equal_channel=count(altered & (d0==0)),
                 remaining_off_reference=count(mask & (after!=ref).any(axis=2)),
                 previously_equal_now_different=count(mask & (before==ref).all(axis=2) & (after!=ref).any(axis=2)))
        assert all(q[k]==measured[k] for k in q if k in measured)
        stats[sector] = q
    return stats


def score(slot):
    rows = list(body_rows(slot))
    report = read(slot/'NATURAL_101_SCORE.json')
    assert report['original_attachments_exact']
    actual, links, measures, trials = {}, [], [], []
    for body in rows:
        region = body.get('surround_reference', {})
        for value in [body,region]:
            for original in value.get('originals_delivery',{}).get('files',[]):
                actual[Path(original['path'])] = original['sha256']
        if body.get('status')=='saved':
            actual[Path(body['path'])] = body['saved_sha256']
        if region.get('status')=='measured':
            measures.append(dict(assessment=body.get('assessment_ref'),box=region['selected_photo_box'],
                                 views={v:channels(region,v) for v in region['views']},
                                 source={f['role']:f['sha256'] for f in region['originals_delivery']['files']}))
        if body.get('status')=='preview_view':
            frames = body['originals_delivery']['files']
            roles = {f['role'].replace('target_angle','oblique').replace('before','source')
                      .replace('preview','candidate'):checked(f)['sha256'] for f in frames}
            assert len(roles)==4
            trials.append(dict(preview=body['preview_ref'],roles=roles,identical_bytes_with=[
                a['assessment'] for a in measures if all(a['source'][k]==d for k,d in roles.items())]))
    final = (slot/'turn_1/FINAL.txt').read_text(encoding='utf-8') if (slot/'turn_1/FINAL.txt').exists() else ''
    for value in re.findall(r'\]\(([^)\r\n]+)\)',final):
        target = Path(re.sub('^/([a-zA-Z]:/)',r'\1',unquote(value)))
        ok = target in actual and target.is_relative_to(slot/'delivery') and target.is_file()
        links.append({'literal':value, 'opens_disclosed_bytes':bool(ok and pin(target)['sha256']==actual[target])})
    return dict(received=pin(slot/'NATURAL_101_SCORE.json'),predictions=measures,drafts=trials,final_links=links)


if __name__=='__main__':
    entries = read(ROOT/'consumer/INPUT_FROZEN.json')['slots']
    save({s:score(ROOT/'consumer/m001'/s) for s in entries}, 'CHANNELS_AND_LINKS.json')
