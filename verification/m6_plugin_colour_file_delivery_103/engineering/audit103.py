"""Reconcile original calls and files without re-encoding a PNG or rewriting a user path."""
import base64
import json
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from ordinary103 import photo, verify_output
from stage103 import ROOT, PUBLIC, ENG, CASES, read, put, pin, ensure, source_pins, identity

B = "44c9035ea0961526dd1de1f2012d684bcf97afce"
NORMAL = {"b_save_001":"artec", "b_lee_001":"lee"}
SLOTS = {**NORMAL, "b_overwrite_001":"artec", "b_missing_001":"lee", "b_discard_001":"lee",
         "b_strict_001":"artec", "b_revert_001":"artec"}
ROLES = ("registered_front","registered_oblique","repaired_front","repaired_oblique","editable_blend")
FIRST = ("GALLERY","FORECAST","PREVIEW","DRAFT_ORIGINALS","REVIEW","SAVE")
END = ("SAVE","DISCARDED_SAVE","SAVE_RETRY","VERIFY","VERIFY_AFTER_USER_CHANGE","COMMIT_AFTER_USER_CHANGE")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def typed_body(frame):
    blocks = frame["result"]["content"]
    text, = [item["text"] for item in blocks if item["type"]=="text"]
    png = [base64.b64decode(item["data"],validate=True) for item in blocks if item["type"]=="image"]
    return json.loads(text), text, [{"sha256":sha256(data).hexdigest(), "bytes":len(data)} for data in png]


def section_end(text, field):
    i = text.index('"' + field + '":')
    value = text.index(':', i) + 1
    while text[value].isspace():
        value += 1
    return json.JSONDecoder().raw_decode(text, value)[1]


def actual(folder):
    protocol = folder/'production'
    events = read(folder/'FILE_EVENTS.json')
    requests = {x["id"]:(x["params"]["arguments"],len(line)) for line in (protocol/'TX.jsonl').open('rb')
                if (x:=json.loads(line)).get('method')=='tools/call'}
    by_id = {row["id"]:key for key,row in events.items()}
    ensure(requests.keys()==by_id.keys(), 'No driver record for ordinary request')
    calls, bodies = {}, {}
    for line in (protocol/'RX.jsonl').open('rb'):
        frame = json.loads(line)
        k = frame.get("id")
        if k not in by_id:
            continue
        stage = by_id[k]
        ensure(stage not in calls, 'Duplicate reply')
        raw = read(folder/(stage+'.json'))
        args, tx_size = requests[k]
        ensure(raw['request']==args and raw['rpc_id']==k, 'Substituted caller action')
        clock = events[stage]["transport"]
        ensure(clock['tx_bytes']==tx_size and clock['rx_bytes']==len(line), 'Clock/wire mismatch')
        body,text,images = typed_body(frame)
        if stage == 'DISCARDED_SAVE':
            ensure(clock['client_response_deliberately_discarded'] and raw['deliberately_discarded'],
                   'Missing actual discarded reply')
        else:
            ensure(raw["value"]==body and images==[{k:r[k] for k in ('sha256','bytes')} for r in raw['images']],
                   'Ordinary bytes differ from recorded result')
        head = {field:section_end(text,field) for field in (
            'protection_choice','registered_originals','retained_uncertainty','comparison_images','user_delivery')
            if field in body}
        ensure(all(end <= 10000 for end in head.values()), f'Late critical receipt in {stage}')
        disk = events[stage]['disk_delta']
        pngs = {p:st for p,st in disk['created'].items() if p.startswith("open_") and p.endswith(".png")}
        for st in pngs.values():
            ensure(st['links']==1 and st['inode'], 'Publication alias')
        if stage == 'VERIFY_AFTER_USER_CHANGE':
            # The previous snapshot was taken at SAVE_RETRY, before the private user action.
            control = read(folder / "USER_CHANGE_BEFORE_REQUERY.json")
            filename = Path(control["prior"]["path"]).relative_to(folder/"delivery").as_posix()
            ensure(not disk["created"], "Unexpected new publication after the user action")
            if control["control"] == "overwrite":
                edit = control["actual_edit"]
                ensure(list(disk["changed"]) == [filename] and not disk["removed"]
                       and all(disk["changed"][filename][k] == edit[k] for k in ("inode", "bytes", "links"))
                       and disk["net_logical_bytes"] == edit["bytes"] - control["prior"]["bytes"],
                       "Unexplained change beyond the observed user overwrite")
            else:
                ensure(disk["removed"] == [filename] and not disk["changed"]
                       and disk["net_logical_bytes"] == -control["prior"]["bytes"], "Unexpected removal")
        if stage in ('VERIFY','SAVE_RETRY','COMMIT_AFTER_USER_CHANGE',
                     'FORECAST_REPEAT','GALLERY_POST_STRICT'):
            ensure(not disk['created'] and not disk['removed'] and not disk['changed'],stage+' repeated output')
        calls[stage] = dict(id=k, op=args['op'], status=body.get('status'), reason=body.get('reason',body.get('error')),
                            goal_delivery=body.get("user_delivery",{}).get("status"),
                            complete_critical_fields_at_char=head, first_10000_sha256=sha256(text[:10000].encode()).hexdigest(),
                            text_characters=len(text), text_bytes=len(text.encode()), inline_png=images, tx=tx_size, rx=len(line),
                            transport_ns=clock['received_ns']-clock['start_ns'], driver_ns=raw.get('wall_ns'),
                            native_ns=body.get('native_wall_ns'), new_png_count=len(pngs),
                            new_png_bytes=sum(x['bytes'] for x in pngs.values()),
                            output_net_logical_bytes=disk['net_logical_bytes'] if stage!='VERIFY_AFTER_USER_CHANGE' else 0,
                            user_delta_before_call=disk['net_logical_bytes'] if stage=='VERIFY_AFTER_USER_CHANGE' else 0,
                            readback_files_check_ns=body.get('user_delivery',{}).get('checked_ns'))
        bodies[stage] = body
    ensure(calls.keys()==events.keys(), 'Unmatched ordinary message')
    return calls, bodies


def prior(family, bodies, calls):
    root, key = CASES[family]
    source = root/'consumer/m001'/key/'service_wire'
    expected = [bodies[stage]['status'] for stage in FIRST]
    baseline, inline, operator = {}, {}, {}
    for frame_path in source.glob('*/OUT.jsonl'):
        with frame_path.open('rb') as stream:
            for line in stream:
                entry=json.loads(line)
                if not entry.get('result',{}).get('content'):
                    continue
                body, text, images=typed_body(entry)
                stage=FIRST[len(baseline)]
                ensure(body['status']==expected[len(baseline)], 'Ineligible earlier task')
                baseline[stage]=body
                inline[stage]=images
                operator[stage]=dict(wire=pin(frame_path),rpc=entry["id"],wire_bytes=len(line),chars=len(text),
                                     protection_end=section_end(text,"protection_choice") if "protection_choice" in body else None)
    ensure(tuple(baseline)==FIRST,'Incomplete old trace')
    for stage in FIRST:
        ensure(inline[stage]==calls[stage]['inline_png'],stage+' actual images changed')
    def no_clock(obj):
        if isinstance(obj,dict):
            return {k:no_clock(v) for k,v in obj.items() if not k.endswith('_ns')}
        return obj
    ensure(no_clock(baseline['FORECAST']['footprint'])==no_clock(bodies['FORECAST']['footprint']),
           'Footprint changed')
    ensure(baseline['FORECAST']['surround_reference']['views']==bodies['FORECAST']['surround_reference']['views'],
           'Two view prediction differs')
    for stage, fields in (("PREVIEW",('rendered_fit','changed_texels','actually_restored')),
                          ("DRAFT_ORIGINALS",('rendered_fit','changed_texels')),
                          ("SAVE",('changed_texels','base_geometry_sha256','evaluated_geometry_sha256',
                                   'shape_key_coordinate_sha256','colour_delivery'))):
        ensure(all(baseline[stage][k]==bodies[stage][k] for k in fields), stage+' actual differs')
    return dict(slot=key,observed=operator,same_9_png_per_original_6_calls=True,
                same_material_set_and_geometry=True,same_optical_prediction_and_result=True)


def check_files(folder, stage, result, claimed, exceptions):
    files = result["originals_delivery"]["files"]
    opened = []
    for row in files:
        target=Path(row['path'])
        check = exceptions.get(target, target)
        ensure(target.is_relative_to(folder/'delivery'), 'Disclosure outside delivery')
        if check == target:
            verify_output(check, folder)
        stamp=photo(check)
        ensure(row["sha256"]==stamp["sha256"] and row["bytes"]==stamp["bytes"],'Misdirected PNG')
        ensure(stamp["links"]==1,'Another source shares the file')
        unique=(stamp['device'],stamp['inode'])
        ensure(unique not in claimed, f"User paths alias {claimed.get(unique)}")
        claimed[unique]=str(target)
        opened.append({**stamp, "advertised":str(target),"role":row['role'],
                       "retained_control_original":check!=target, "stage":stage})
    return opened


def slot(folder, family, claimed):
    name=folder.parent.name
    result=read(folder/'RESULT.json')
    armed=read(folder/'ARMED.json')['local_refine']
    monitor=read(folder/'WINDOW_MEMORY.json')
    closed=read(folder/'production/CLOSED.json')
    owner=result['owned_close']
    ensure(read(result['product']['path'])['product']['commit']==B and result['source_unchanged']
           and owner['exit_code']==0 and owner['process_reaped'] and owner['original_addon_unchanged']
           and not owner['released_port']['any_listener'] and closed['exit_code']==0 and closed['reader_closed']
           and not closed['forced'] and not monitor['failure'], 'Exit or source changed')
    calls,bodies=actual(folder)
    summary=dict(generation=name, family=family, status=result['status'], wall_ns=result['wall_ns'],
                 reason=pin(folder/'RESULT.json'), instrument=pin(folder/'FILE_EVENTS.json'),
                 transport=[pin(folder/'production'/x) for x in ('TX.jsonl','RX.jsonl')], stdio_close=closed,
                 released=owner['released_port'], peak_working_set_bytes=monitor['sampled_group_peak_bytes'],
                 calls=calls, total_new_png_bytes=sum(c["new_png_bytes"] for c in calls.values()))
    # A parent PID can outlive the process that created it. The old walker used
    # PPIDs alone and admitted two demonstrably pre-existing processes here.
    summary["rss_concurrent_pid_count_max"] = max(len(r["pids"]) for r in monitor["samples"])
    summary["rss_raw"] = pin(folder/"WINDOW_MEMORY.json")
    if name == "b_overwrite_001":
        old = read(ENG/"RSS_OUTSIDE_PRIOR.json")
        previous_pids = {item["pid"] for item in old["prior"] if item["born_before_workspace"]}
        ensure(previous_pids and any(previous_pids <= set(t["pids"]) for t in monitor["samples"]),
               "Memory warning no longer reproduces")
        summary["unattributable_ppid_peak_do_not_use"] = monitor["sampled_group_peak_bytes"]
        summary["peak_working_set_bytes"] = None
        summary["rss_reason"] = "Other processes started hours before this isolated Blender were counted."
        summary["rss_preexisting"] = pin(ENG/"RSS_OUTSIDE_PRIOR.json")
    gallery, forecast=bodies["GALLERY"], bodies["FORECAST"]
    expected=read(PUBLIC)
    ensure(forecast["selection"]["box"]==expected['box' if family=='artec' else 'lee_box']
           and not forecast["strict_photo_constraint"] and forecast["read_only"] and not forecast["writes"]
           and forecast["trial_unused"] and not forecast["colour_edit_authorized"]
           and forecast['protection_choice']['selected'] is None, 'Wrong selected scope or rights')
    ensure(read(folder/'NATIVE_BEFORE.json')['response']==read(folder/'NATIVE_AFTER_FORECAST.json')['response'],
           'Forecast changed live input')
    original=gallery['registered_originals']['links']
    ensure(set(original)==set(ROLES[:2]) and forecast['registered_originals']['links']==original, 'Input files unknown')
    summary['originals']=original
    exceptions={}
    if name in ('b_missing_001','b_overwrite_001'):
        pre=read(folder/'USER_CHANGE_BEFORE_REQUERY.json')
        post=read(folder/'USER_CHANGE_VERIFIED.json')
        ensure(post['all_untouched'] and post['kept_user_state'] and post['responses']==['incomplete','incomplete'],
               'Substituted delivery silently approved')
        target=Path(pre["prior"]["path"])
        if name=='b_missing_001':
            ensure(not target.exists(), 'Recreated moved file')
            exceptions[target]=Path(pre["moved"]["path"])
        else:
            now=photo(target)
            ensure(now['inode']==pre['prior']['inode'] and now['rgb']==pre['prior']['rgb']
                   and now['sha256']!=pre['prior']['sha256'] and now==pre['actual_edit'], 'Overwrite changed')
            exceptions[target]=Path(pre["original_copy"]["path"])
        for stage in ('VERIFY_AFTER_USER_CHANGE','COMMIT_AFTER_USER_CHANGE'):
            delivery=bodies[stage]['user_delivery']
            ensure(delivery['status']=='incomplete' and not delivery['links'], 'False complete after change')
        summary['change_check']=post
    opened=check_files(folder,'gallery',gallery,claimed,exceptions)
    ensure(len(opened)==2 and all(o['sha256']==armed['skin_appearance']['photos'][o['role']]['file']['sha256']
            for o in opened), 'Registered file not identical')
    visual=check_files(folder,'isolated_comparison',forecast['surround_reference'],claimed,exceptions)
    ensure(len(visual)==6 and len(calls['FORECAST']['inline_png'])==3
           and forecast['surround_reference']['renders_completed']==6, 'Forecast changed')
    summary['opened']=opened+visual
    if name=='b_strict_001':
        strict=bodies['STRICT_DECISION']
        ensure(result['status']=='strict_pretrial_refusal' and not strict['temporary_live_colour_write']
               and strict['trial_unused'] and strict['strict_photo_constraint']
               and strict['registered_originals']['links']==original and not any('user_delivery' in x for x in bodies.values())
               and all(f['publication']=='reused' for f in bodies['GALLERY_POST_STRICT']['originals_delivery']['files'])
               and not bodies['FORECAST_REPEAT']['surround_reference']['renders_completed']
               and result['native_unchanged'], 'Strict path failed')
        return summary
    view=bodies['DRAFT_ORIGINALS']
    photos=check_files(folder,'review',view,claimed,exceptions)
    ensure(len(photos)==4 and view['registered_originals']['links']==original
           and [x["sha256"] for x in photos]==[x["sha256"] for x in calls["DRAFT_ORIGINALS"]["inline_png"]]
           and result['forecast_actual_candidate_byte_agreement'] and view['render_process'] is None,
           'Same draft photographs missing')
    summary['opened'].extend(photos)
    summary['same_rgb_before_render']=all(p["rgb"]==q["rgb"] for p,q in zip(opened, photos[::2],strict=True))
    summary['same_file_bytes_before_render']=[p['sha256']==q['sha256'] for p,q in zip(opened,photos[::2],strict=True)]
    summary['changed_texels']=bodies['PREVIEW']['changed_texels']
    if name=='b_revert_001':
        refused=[c for k,c in calls.items() if k.startswith(('WRONG_SESSION_','FOREIGN_'))]
        ensure(len(refused)==6 and all(c["status"]=="error" for c in refused)
               and result['status']=='trial_reverted' and result['native_unchanged']
               and not any('user_delivery' in x for x in bodies.values()), 'Invalid cross claims')
        return summary
    first='DISCARDED_SAVE' if name=='b_discard_001' else 'SAVE'
    saved=bodies[first]
    registration=digest([armed[k] for k in ('session_id','input_sha256','skin_appearance','visual')])
    ensure(saved['colour_photos']==dict(registration=registration, baseline=gallery['image_binding'],
           active=view['image_binding'], review_sha256=[x['sha256'] for x in photos])
           and bodies['REVIEW']['review_ref']==saved['review_ref'] and
           saved['preview_ref']==bodies['REVIEW']['preview_ref']==view['preview_ref'], 'Wrong registration')
    path=verify_output(saved["path"],folder)
    ensure(pin(path)==result["delivery"] and saved['saved_sha256']==pin(path)["sha256"], 'Wrong user blend')
    links={**original, 'editable_blend': path.as_posix(),
           'repaired_front':Path(photos[1]["advertised"]).as_posix(),
           'repaired_oblique':Path(photos[3]["advertised"]).as_posix()}
    for stage in (first,'VERIFY','SAVE_RETRY'):
        reply=bodies[stage]
        bundle=reply['user_delivery']
        proof=reply if stage=='VERIFY' else reply['verification']
        ensure(bundle['status']=='complete' and set(bundle['links'])==set(ROLES) and bundle['links']==links
               and reply['operation_id']==saved['operation_id'] and proof['verified'] and not proof["save_reapplied"]
               and proof['verification_cache_hit']==(stage!=first), 'Wrong initial or repeated delivery')
    check=saved['verification']['verification']['process']
    ensure(check['exit_code']==0 and check['process_reaped'], 'Readback failed')
    summary.update(verified_readback_process_ns=check['duration_ns'], saved=pin(path),
                   first_five_paths_at_save=links, lost_response=first=='DISCARDED_SAVE')
    if name in NORMAL:
        summary['archived_comparison']=prior(family,bodies,calls)
    return summary


def audit(out):
    ensure(out.parent.resolve()==ENG,'Use the private receipts directory')
    inputs=read(PUBLIC)
    protected={}
    for case in ('cases','lee'):
        for meta in inputs[case].values():
            for original in source_pins(meta):
                detail=identity(original["path"])
                ensure(detail['links']==1 and pin(original['path'])==original, 'Changed 103 input')
                protected[(detail['device'],detail['inode'])]=detail["path"]
    observed=[slot(ENG/k/'texture',v,protected) for k,v in SLOTS.items()]
    calls=[c for w in observed for c in w['calls'].values()]
    answer=dict(cycle=ROOT.name,ordinary_commit=B,inputs=pin(PUBLIC),windows=observed,
                previous_receipt_with_unusable_overwrite_memory=pin(ENG/'ORDINARY_103.json'),
                first_audit_fault=pin(ENG/'AUDIT_FAILURE_001.json'),
                business_count=len(calls),request_bytes=sum(c['tx'] for c in calls),
                response_bytes=sum(c['rx'] for c in calls),sum_windows_overlap_ns=sum(w["wall_ns"] for w in observed),
                distinct_opened_user_png_records=sum(len(w['opened']) for w in observed))
    for w in observed:
        print(w['generation'], w['status'], len(w['calls']), round(w['wall_ns']/1e9,3),w['total_new_png_bytes'])
    return put(out,answer)


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('--output',type=Path,default=ENG/'ORDINARY_103_FINAL.json')
    print(audit(cli.parse_args().output))
