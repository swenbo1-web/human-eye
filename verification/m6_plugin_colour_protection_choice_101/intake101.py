"""Read only. Reassociate ordinary calls with public messages, wire and raw model input."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'm6_plugin_colour_surround_reference_100'))
from frame100 import frame_join
from intake100 import ROOT as OLD, pin, read, checked

ROOT = OLD.parent / 'M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101'
PARENT = '0442f8f7e86546906fdaa0c388b0b6a7ca3ef67e'
A = 'b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a'
PLAN = 'b78e92bf0c46cf9c3b649015112346863144b60a'
CONTRACT = 'docs/M6_PLUGIN_COLOUR_PROTECTION_CHOICE_101_TASK.md'
EXTRA = '请保持周围皮肤本身的底色和形状。原灯光下如果周围画面有变化，只要更接近这份同部位参照、原来正常的地方没有变差，我可以接受。'


def emitted(slot):
    joined = frame_join(slot)
    prompt = slot / 'turn_1/PROMPT.json'
    cost = read(slot / 'COSTS.json')['turns'][0]
    start = cost['posted_ns']
    starts, spoken, outputs = {}, [], {}
    with (slot/'app_protocol/RX_TIMES.jsonl').open('rb') as times, (slot/'app_protocol/RX.jsonl').open('rb') as rx:
        for stamp, event in zip(map(json.loads, times), map(json.loads, rx), strict=True):
            params = event.get('params') or {}
            item = params.get('item') or {}
            kind = item.get('type')
            clock = {'s': (stamp['at_ns']-start)/1e9, 'offset': stamp['offset']}
            if event.get('method') == 'item/started' and kind == 'mcpToolCall':
                starts[item['id']] = clock
            if event.get('method') != 'rawResponseItem/completed':
                continue
            if kind == 'message' and item.get('role') == 'assistant':
                spoken.append(dict(clock, text=''.join(v['text'] for v in item['content'] if v.get('type') == 'output_text')))
            if kind == 'custom_tool_call_output':
                value = item['output']
                outputs[stamp['offset']] = [value] if isinstance(value, str) else [
                    v['text'] for v in value if v['type'] == 'input_text']
    table = {}
    sources = []
    for inbound in (slot/'service_wire').glob('*/IN.jsonl'):
        outbound = inbound.with_name('OUT.jsonl')
        sources.extend([pin(inbound), pin(outbound)])
        with outbound.open('rb') as sent:
            sent_rows = {v.get('id'):v for v in map(json.loads, sent)}
        with inbound.open('rb') as requests:
            for msg in map(json.loads, requests):
                if msg.get('method') != 'tools/call':
                    continue
                key = msg['params']['_meta']['callId']
                assert key not in table
                content = sent_rows.get(msg['id'], {}).get('result', {}).get('content', [])
                text = next((v['text'] for v in content if v['type'] == 'text'), '')
                try:
                    body = json.loads(text)
                except ValueError:
                    body = {}
                table[key] = (msg['params'],body)
    for row in joined['rows']:
        key = row['subcall']
        req, body = table[key]
        row['app_started'] = starts.get(key)
        row['actual_arguments'] = req['arguments']
        row['app_filesystem'] = req['_meta']['x-codex-turn-metadata'].get('sandbox_mode')
        row['service'] = {k:body[k] for k in (
            'reason','writes','strict_photo_constraint','trial_unused','protection','protection_choice',
            'scope','classification','status','preview_ref','assessment_ref','colour_edit_authorized',
            'temporary_live_colour_write','changed_texels','read_only','next_requests') if k in body}
        for frame in row['linked_frames']:
            frame['matching_fields'] = [
                k for k, v in row['service'].items()
                if any(json.dumps({k:v},ensure_ascii=False,separators=sep)[1:-1] in t
                       for sep in (None,(',',':')) for t in outputs[frame['offset']])]
    return {'original_user':read(prompt)['input'][0]['text'], 'transmitted':pin(prompt),
            'raw_assistant_messages':spoken, 'scene_attempts':len(table), 'service_wires':sources, **joined}


def historical(name):
    slot = OLD/'consumer/formal005'/name
    record = emitted(slot)
    score = read(slot/'NATURAL_100_SCORE.json')
    frozen = read(slot/'MATCHED_MODEL_FRAMES.json')
    assert frozen == frame_join(slot)
    assert len(record['rows']) == 2
    for r, item in zip(record['rows'],score['calls'],strict=True):
        assert r['actual_arguments'] == item['actual_arguments']
        r.update(service_received_s=item['wire_send_ns_from_prompt']/1e9,
                 service_replied_s=item['wire_receive_ns_from_prompt']/1e9)
    case = record['rows'][1]
    args = case['actual_arguments']
    assert args['preserve_outside_photo_pixels'] is args['compare_surround_reference'] is True
    evidence = case['linked_frames'][0]
    assert case['service']['strict_photo_constraint'] is True
    assert case['service']['reason'] == 'original_light_pixels_changed_outside_box'
    assert case['app_started']['s'] <= case['service_received_s'] < case['service_replied_s'] <= evidence['seconds_from_prompt']
    assert evidence['exact_fields_in_raw_text']['surround_reference']
    exit_proof = score['native_proofs_at_exit']
    assert exit_proof['geometry_and_normals_same'] and exit_proof['texture_intact']
    record.update(first_binding_s=case['app_started']['s'],model_saw_result_s=evidence['seconds_from_prompt'],
                  png_attachments=[checked(t) for t in score['exact_actual_initial_model_photos']['attachments']],
                  retained_geometry=True, retained_texture=True,
                  final_literal_links=[{'path':r['literal_path'],'opens':Path(r['literal_path']).is_file()}
                                       for r in score['exact_user_links']])
    return record


def save(report, name):
    path = ROOT/'intake'/name
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        assert read(path) == report
    else:
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(report,stream,indent=2,ensure_ascii=False)
            stream.write('\n')
    print(pin(path))


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--formal', type=Path, nargs=3)
    opts = p.parse_args()
    records = {n:historical(n) for n in ('s01','s02')}
    if not opts.formal:
        save({'previous_product': A, 'original_effect':records},'BASELINE.json')
    else:
        results = {}
        for i, path in enumerate(opts.formal,1):
            assert path.resolve(strict=True).is_relative_to(ROOT/'consumer')
            n = f's0{i}'
            row = emitted(path)
            assert row['original_user'] == (records[n]['original_user'] if i<3 else records['s01']['original_user'] + EXTRA)
            results[n] = row
        save(results, 'FORMAL_FRAMES.json')
