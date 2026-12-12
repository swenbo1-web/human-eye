"""103 live Blender and production protocol. The observer records files outside RPC timings."""
from argparse import ArgumentParser
from functools import partial
import json
from pathlib import Path
from time import perf_counter_ns
from hashlib import sha256
from PIL import Image

from stage103 import ROOT, ENG, PUBLIC, host, legacy, colour, old, ensure, read, pin, put, source_pins, identity


def inventory(output):
    rows = {}
    for path in sorted(output.rglob('*')):
        if not path.is_file():
            continue
        ensure(not path.is_symlink() and path.resolve().is_relative_to(output.resolve()), 'Redirected product output')
        stat = path.stat()
        rows[path.relative_to(output).as_posix()] = dict(inode=stat.st_ino, links=stat.st_nlink,
                                                        bytes=stat.st_size, mtime_ns=stat.st_mtime_ns)
    return rows


def compare_disk(before, after):
    new = sorted(after.keys() - before.keys())
    gone = sorted(before.keys() - after.keys())
    changed = [k for k in after if k in before and after[k] != before[k]]
    return dict(created={k: after[k] for k in new}, removed=gone, changed={k: after[k] for k in changed},
                total_retained_bytes=sum(x["bytes"] for x in after.values()),
                created_logical_bytes=sum(after[k]["bytes"] for k in new),
                net_logical_bytes=sum(x["bytes"] for x in after.values()) - sum(x["bytes"] for x in before.values()))


def photo(path):
    with Image.open(path) as im:
        im.load()
        ensure(im.format == "PNG" and im.size == (1440, 1440), 'Unverified image')
        return {**pin(path), **identity(path), 'rgb': sha256(im.convert('RGB').tobytes()).hexdigest()}


def files(paths):
    return {str(p): {**pin(p), **identity(p)} for p in paths}


def verify_output(path, folder):
    path = Path(path)
    root = (folder/'delivery').resolve()
    ensure(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root)
           and root.is_relative_to(ROOT.resolve()) and path.stat().st_nlink == 1,
           'Protected, linked or outside this control folder')
    return path


def scene_read(owner, folder, subject, tag):
    return colour.capture(owner, folder, tag, subject)


class Calls:
    def __init__(self, client, folder):
        self.client, self.folder = client, folder
        self.output = folder/'delivery'
        self.rows = {}
        self.last = inventory(self.output)

    def __call__(self, stage, op=None, *, values=None, discard=False):
        try:
            if discard:
                request = dict(session_id=host.host.SESSION, **{k: v for k, v in values.items() if k != "session_id"})
                answer = self.client.rpc("tools/call", {"name": colour.TOOL, "arguments": request}, discard=True)
                ensure(answer is None, 'Undiscarded response')
                put(self.folder/(stage+'.json'), dict(request=request, rpc_id=self.client.sequence,
                                                     deliberately_discarded=True))
                return
            return colour.ordinary(self.client, self.folder, stage, op, arguments=values)
        finally:
            now = inventory(self.output)
            self.rows[stage] = dict(id=self.client.sequence, disk_delta=compare_disk(self.last, now),
                                    transport=read(self.folder/'production'/f'{self.client.sequence:03}_CLOCK.json'))
            self.last = now

    def finish(self):
        return put(self.folder/'FILE_EVENTS.json', self.rows)


def positive_sources(directory):
    slot = directory/'texture'
    result = read(slot/'RESULT.json')
    ensure(result["status"] == 'trial_saved_verified', 'Need a real independent prior user file set')
    return [Path(r["path"]) for r in read(slot/'GALLERY.json')["value"]["originals_delivery"]["files"]] + [
        Path(r["path"]) for r in result["review_originals"]] + [Path(result["delivery"]["path"])]


def user_change(work, call, folder, selection, stored, result, action):
    """Use only isolated files below the dedicated destructive-test slot."""
    view = read(folder/'DRAFT_ORIGINALS.json')['value']
    early = read(folder/'GALLERY.json')['value']
    gallery = {x['role']: x for x in early['originals_delivery']['files']}
    prepared = {x['role']: x for x in view['originals_delivery']['files']}
    target = verify_output(stored['registered_front' if action == 'overwrite' else 'repaired_oblique'], folder)
    expected = gallery['front'] if action == 'overwrite' else prepared['target_angle_preview']
    ensure(target.samefile(expected['path']), 'Unexpected public identity')
    references = [Path(x['path']) for x in work]
    references.extend(positive_sources(ENG/selection))
    references.extend(path for path in (folder/'delivery').rglob('*')
                      if path.is_file() and path.suffix.lower() in ('.blend','.png') and path != target)
    ensure(all(not path.samefile(target) for path in references), "Cannot test writing an alias")
    before = files(references)
    ensure(any('.local_refine_views' in p for p in before), 'No internal evidence')
    own = photo(target)
    ensure(own['sha256'] == expected['sha256'], 'Target changed before test')
    decision = read(folder/'SAVE.json')['request']
    check = {'operation_id': decision['operation_id']}
    control = {'prior': own, 'untouched': before, 'control': action}
    backup = folder/'user_original_copy.png'
    with target.open('rb') as inp, backup.open('xb') as out:
        out.write(inp.read())
    ensure(pin(backup)['sha256'] == own['sha256'], 'No copy of visible original')
    control['original_copy'] = pin(backup)
    if action == "overwrite":
        different = verify_output(prepared['front_before']['path'], folder)
        data = photo(different)
        ensure(data['rgb'] == own['rgb'] and data['sha256'] != own['sha256'], 'Need same RGB and different bytes')
        with target.open('r+b') as stream:
            stream.write(different.read_bytes())
            stream.truncate()
        changed = photo(target)
        ensure(changed['inode'] == own['inode'] and changed['sha256'] == data['sha256'], 'Not overwritten in place')
        control['actual_edit'] = changed
    else:
        moved = folder/'user_moved.png'
        ensure(not moved.exists(), 'Would replace existing local evidence')
        target.rename(moved)
        control["moved"] = pin(moved)
    put(folder/'USER_CHANGE_BEFORE_REQUERY.json', control)
    replies = []
    for stage in ('VERIFY_AFTER_USER_CHANGE','COMMIT_AFTER_USER_CHANGE'):
        is_read = stage.startswith("VERIFY")
        receipt = call(stage, 'verify_delivery' if is_read else None, values=check if is_read else decision)
        replies.append(receipt['value'].get('user_delivery', {}).get('status'))
        ensure(files(references)==before, 'Changed an independent input, internal file, or other user product')
        if action == 'overwrite':
            ensure(photo(target)==changed, 'Existing user photo was replaced')
        else:
            ensure(not target.exists() and pin(moved)==control['moved'], 'Restored missing picture or altered moved copy')
    result["user_control"] = put(folder/'USER_CHANGE_VERIFIED.json',
                                 {"responses": replies, "all_untouched": True, "protected_file_count": len(before),
                                  "kept_user_state": True, "after": pin(target if action == "overwrite" else moved)})
    ensure(replies == ["incomplete", "incomplete"], 'Incorrect user delivery after change')


def trial(owner, folder, lane, subject, state, result, call, offer, action, peer):
    trial = call("PREVIEW", values=colour.action(colour.allowed(offer)))
    result['preview'] = pin(folder/'PREVIEW.json')
    body = trial['value']
    ensure(not trial['is_error'] and body['status']=='previewed', 'Ordinary trial refused')
    ref = body['preview_ref']
    active = scene_read(owner, folder, subject, "ACTUAL_ACTIVE")
    ensure(colour.without_appearance(active) == colour.without_appearance(state) and
           all(active['meshes'][k] == row for k, row in state['meshes'].items() if k != subject)
           and active['meshes'][subject]['materials'] != state['meshes'][subject]['materials'],
           'Trial changed unrelated objects or colours were not edited')
    shown = call('DRAFT_ORIGINALS', 'view_preview', values={'preview_ref': ref, 'view_set':'decision'})
    ensure(shown['value']['preview_ref'] == ref, 'Wrong draft shown')
    result['view'] = pin(folder/'DRAFT_ORIGINALS.json')
    result["review_originals"] = old.old.photos_checked(shown)
    forecast = {item['role']: item['sha256'] for item in result["forecast_originals"]}
    seen = {item['role']: item['sha256'] for item in result["review_originals"]}
    result["forecast_actual_candidate_byte_agreement"] = (
        forecast["front_candidate"] == seen["front_preview"]
        and forecast["oblique_candidate"] == seen["target_angle_preview"])
    review = call('REVIEW', 'review', values={'preview_ref':ref})
    reviewed = review['value']
    ensure(not review['is_error'] and reviewed['preview_ref']==ref, 'Wrong review')
    result['review'] = pin(folder/'REVIEW.json')
    decision = colour.action(reviewed['next_requests']['save'])
    if action == 'revert':
        # No other session's proof is allowed to select this user's retained file.
        for family in (peer, 'b_lee_001'):
            prior = read(ENG/family/'texture/SAVE.json')['request']
            for tag, kwargs in (('FOREIGN_REVIEW', {'review_ref':prior['review_ref']}),
                                ('FOREIGN_DRAFT', {'preview_ref':prior['preview_ref']}),
                                ('WRONG_SESSION', {'session_id':prior['session_id']})):
                error = call(f'{tag}_{family}', values={**decision, **kwargs})
                colour.guard(error)
                ensure(not list((folder/'delivery').glob('*.blend')), 'Other identity persisted this draft')
        ensure(scene_read(owner,folder,subject,'AFTER_WRONG_CLAIMS')==active,'Changed draft on invalid claim')
        result["active_clone"] = old.old.qa_owned_readback(folder, owner, subject, ref)
        restored = call('REVERT', 'revert', values={'preview_ref':ref})
        ensure(not restored['is_error'] and restored['value']['status']=='reverted' and
               scene_read(owner,folder,subject,'AFTER_ACTUAL_REVERT')==state and
               not list((folder/'delivery').glob('*.blend')), 'Revert failed')
        result.update(status='trial_reverted', native_unchanged=True, revert=pin(folder/'REVERT.json'))
        return

    if action == 'discard':
        call("DISCARDED_SAVE", values=decision, discard=True)
    else:
        call("SAVE", values=decision)
    actual = list((folder/'delivery').glob('*.blend'))
    ensure(len(actual)==1, 'Expected exactly one ordinary delivery')
    editable = actual[0]
    result["delivery"] = pin(editable)
    before = (identity(editable), editable.stat().st_mtime_ns)
    check = call('VERIFY', 'verify_delivery', values={'operation_id':decision['operation_id']})
    retry = call("SAVE_RETRY", values=decision)
    receipt = read(folder/'SAVE.json') if action != 'discard' else retry
    result.update(save=pin(folder/('SAVE.json' if action != 'discard' else 'SAVE_RETRY.json')),
                  verification=pin(folder/'VERIFY.json'), repeated_commit=pin(folder/'SAVE_RETRY.json'))
    ensure(all(not r['is_error'] for r in (receipt, check, retry)) and check['value']['verified'] and
           list((folder/'delivery').glob('*.blend')) == actual and pin(editable)==result['delivery']
           and before == (identity(editable),editable.stat().st_mtime_ns), 'Not an idempotent save')
    statuses = [r['value'].get('user_delivery',{}).get('status') for r in (receipt, check, retry)]
    ensure(statuses == ['complete'] * 3, 'Incomplete eligible ordinary delivery ' + repr(statuses))
    links = receipt['value']['user_delivery']['links']
    ensure(all(links == r['value']['user_delivery']['links'] for r in (check,retry)), 'Requery changed links')
    result.update(status="trial_saved_verified", ordinary_verified=True, direct_user_links=links)
    if action in ('overwrite','missing'):
        work = [r for case in lane['protected_cases'].values() for r in source_pins(case)]
        user_change(work, call, folder, peer, links, result, action)
        ensure(list((folder/'delivery').glob('*.blend')) == actual and pin(editable)==result['delivery']
               and before == (identity(editable),editable.stat().st_mtime_ns), 'Second save after user change')
        result.update(status='user_change_preserved_and_incomplete')


def exercise(owner, client, folder, lane, result, call, box, action, peer):
    old.old.catalogue(folder, client, result)
    subject = lane['source']['object_name']
    native = scene_read(owner, folder, subject, 'NATIVE_BEFORE')
    gallery = call('GALLERY',colour.ASSESS)
    result['gallery'] = pin(folder/'GALLERY.json')
    current = gallery['value']
    selected = dict(picture_ref=current['photos']['front']['picture_ref'], box=box, reference_id=current['reference']['id'],
                    compare_surround_reference=True)
    with old.Window(owner.pid,client.process.pid) as meter:
        initial = call("FORECAST", colour.ASSESS, values=selected)
    proof, sources = old.prediction_originals(initial)
    result.update(assessment=pin(folder/'FORECAST.json'), forecast_memory=put(folder/'FORECAST_MEMORY.json',meter.readback()),
                  forecast_originals=sources, report=proof, actual_box=box)
    split = legacy.checked_neutral(initial)
    ensure(scene_read(owner,folder,subject,'NATIVE_AFTER_FORECAST')==native and
           split['conditions']['material_and_improvement']['met'] and not split['conditions']['exact_photo']['met'],
           'Expected neutral candidate and strict refusal')
    if action == 'strict':
        with old.Window(owner.pid,client.process.pid) as meter:
            repeat = call("FORECAST_REPEAT", colour.ASSESS, values=selected)
        result.update(repeat=pin(folder/'FORECAST_REPEAT.json'),
                      repeated_memory=put(folder/'FORECAST_REPEAT_MEMORY.json',meter.readback()))
        proof2,_ = old.prediction_originals(repeat, repeated=True)
        ensure(legacy.checked_neutral(repeat) == split and proof2['cache_hit'] and
               proof2['renders_completed']==0 and proof2['views']==proof['views'], 'Retried comparison changed')
        obsolete = call('PRIOR_TICKET', values=colour.action(colour.allowed(initial)))
        colour.guard(obsolete)
        refused = call('STRICT_DECISION',values=colour.action(repeat['value']['next_requests']['check_strict']))
        result['strict_decision'] = pin(folder/'STRICT_DECISION.json')
        colour.guard(refused)
        strict = refused['value']
        gallery2 = call('GALLERY_POST_STRICT',colour.ASSESS)
        ensure(strict['reason']=='original_light_pixels_changed_outside_box' and strict['trial_unused']
               and not strict['temporary_live_colour_write'] and gallery2['value']['strict_photo_constraint']
               and gallery2['value']['scope']['trial_unused'] and
               scene_read(owner,folder,subject,"AFTER_DECISION")==native and
               not list((folder/'delivery').glob('*.blend')), 'Strict escaped or consumed trial')
        result.update(status='strict_pretrial_refusal', native_unchanged=True)
        return
    trial(owner,folder,lane,subject,native,result,call,initial,action,peer)


def observed(case, folder, owner, client, lane, result, *, box, action, peer):
    calls = Calls(client,folder)
    monitor = old.Window(owner.pid,client.process.pid)
    try:
        with monitor:
            exercise(owner,client,folder,lane,result,calls,box,action,peer)
    finally:
        result["file_events"] = calls.finish()
        result["all_memory"] = put(folder/'WINDOW_MEMORY.json',monitor.readback())


def run(generation, action, branch, commit, product, peer):
    selected = read(PUBLIC)
    cases = selected['cases' if branch=='artec' else 'lee']
    src = cases['texture']
    lane = host.lee_lane(src)
    lane['protected_cases'] = cases
    config = colour.arm(lane, src, colour.visible_reference(cases['healthy'], 'same-side-source'))
    box = selected['box' if branch=='artec' else 'lee_box']
    package = old.old.export(commit, ROOT/product/'PRODUCT.json')
    host.ROOT = ROOT
    return host.run(generation, 'texture', package, lane, partial(observed, box=box, action=action, peer=peer),
                    candidate=config, product_commit=commit)


if __name__ == '__main__':
    cli = ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('action', choices=['save','strict','revert','overwrite','missing','discard'])
    cli.add_argument('--branch', choices=['artec','lee'], default='artec')
    cli.add_argument('--peer', default='b_save_001')
    cli.add_argument('--commit', required=True)
    cli.add_argument('--product', default='product_B')
    result = run(**vars(cli.parse_args()))
    if result["status"]=="driver_failure":
        print(result["exception"][-950:])
        raise SystemExit(1)
