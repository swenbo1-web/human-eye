"""Time synchronous delta encoding and privately owned JSON decoding on recorded native replies."""
from copy import deepcopy
import json
from statistics import median
import time

from common import alternate, digest, dump, paired, require, with_globals


def run(archive):
    from human_eye_plugin import blender_mcp_host as bridge
    from human_eye_plugin import scene_residency as residency

    # Views remain inside the synchronous JSON writer. The caller never receives the view.
    encode_view = with_globals(residency.encode_capture, deepcopy=lambda value: value)

    class OwnedDecoder(residency.SceneDeltaDecoder):
        """Only claim the freshly parsed top-level payload. Keep all cache detachment rules."""
        def __init__(self):
            super().__init__()
            self.owned = None
            def copy_field(obj):
                return obj if obj is self.owned else deepcopy(obj)
            self.consume = with_globals(residency.SceneDeltaDecoder._apply, deepcopy=copy_field)

        def _apply(self, packet):
            self.owned = packet['capture']
            try:
                return self.consume(self, packet)
            finally:
                self.owned = None

    def envelope(name):
        text = archive.read(name).decode('utf8').replace('\r\n', '\n')
        require(text.startswith(bridge.RPC_PREFIX) and text.endswith('\n'), name)
        doc = bridge._loads(text[len(bridge.RPC_PREFIX):-1])
        data = doc['result']
        require(data['schema'] == residency.PROTOCOL and
                data['capture']['binding']['host_source_sha256'] == archive.summary['installed']['candidate']['host'],
                'native delta identity')
        return doc

    def check_wire(a, b):
        # The producer enumerates this field from a Python set. Different processes may permute it.
        for result in (a, b):
            require(len(result['live_resources']) == len(set(result['live_resources'])), 'duplicate resource')
        require(digest(dict(a, live_resources=sorted(a['live_resources']))) ==
                digest(dict(b, live_resources=sorted(b['live_resources']))), 'native delta replay')

    def reconstruct(past, current):
        decoder = residency.SceneDeltaDecoder()
        resources = {}
        bindings = {}
        for doc in past + [current]:
            data = doc['result']
            resources.update({r['id']: dict(r, resource_id=r['id']) for r in data['resources']})
            for mesh in data['capture']['capture']['meshes']:
                ref = mesh['_scene_resource']
                resource = resources[ref['id']]
                require(resource['revision'] == ref['revision'], 'resource reconstruction')
                bindings[mesh['object_id']] = resource, ref['matrix'], ref['scale']
            known = decoder.baseline()
            capture = decoder.apply(data)
        live = set(current['result']['live_resources'])
        bindings = {oid: entry for oid, entry in bindings.items() if entry[0]['resource_id'] in live}
        check_wire(residency.encode_capture(capture, known, bindings), current['result'])
        return capture, known, bindings

    arms = ['base', 'encode_view', 'decode_owned', 'both']
    def replay(doc, inputs, decoder, arm):
        encode = encode_view if arm in ('encode_view', 'both') else residency.encode_capture
        stamps = [time.perf_counter_ns()]
        delta = encode(*inputs)
        stamps.append(time.perf_counter_ns())
        inner = bridge.RPC_PREFIX + dump(dict(doc, result=delta)) + '\n'
        stamps.append(time.perf_counter_ns())
        outer = dump(dict(status='success', result=dict(executed=True, result=inner))).encode('utf8')
        stamps.append(time.perf_counter_ns())
        boundary = bridge._JSONObjectBoundary()
        for start in range(0, len(outer), 65536):
            end = boundary.feed(outer[start:start+65536])
            require(end == (start + 65536 >= len(outer)), 'outer frame')
        stamps.append(time.perf_counter_ns())
        restored = bridge._loads(outer.decode('utf8'))['result']['result']
        stamps.append(time.perf_counter_ns())
        parsed = bridge._loads(restored[len(bridge.RPC_PREFIX):-1])
        stamps.append(time.perf_counter_ns())
        payload = decoder.apply(parsed['result'])
        stamps.append(time.perf_counter_ns())
        keys = ('delta_encode', 'inner_write', 'outer_write', 'outer_frame', 'outer_parse', 'inner_parse', 'delta_decode')
        return payload, inner, dict(total=stamps[-1]-stamps[0], **dict(zip(keys, (b-a for a,b in zip(stamps,stamps[1:])))))

    all_cases = {}
    primary = archive.json('live/live.json')
    for name in ('D48', 'G60', 'Assembly', 'G508'):
        scans = name in ('G60','Assembly')
        calls = 4 if scans else 2
        for mode, offset in [('nearest', 1)] + ([('scan', 3)] if scans else []):
            windows = []
            pooled = []
            stage_rows = {a: [] for a in arms}
            for i in range(4):
                arm_index = primary['scenes'][name]['rounds'][i]['order'].index('candidate')
                first = 1 + calls * arm_index
                prefix = f'live/{name}/{i+1}/native'
                docs = [envelope(f'{prefix}/call_{j}/stdout.txt') for j in range(first, first+offset+1)]
                past, doc = docs[:-1], docs[-1]
                require(not doc['result']['resources'], 'expected a warm delta')
                inputs = reconstruct(past, doc)
                expected = digest(inputs[0])
                decoders = {}
                for arm in arms:
                    decoder = OwnedDecoder() if arm in ('decode_owned', 'both') else residency.SceneDeltaDecoder()
                    for previous in past:
                        decoder.apply(deepcopy(previous['result']))
                    decoders[arm] = decoder
                rows = []
                for j in range(8):
                    order = alternate(arms, j+i)
                    row = dict(order=order)
                    wire = None
                    for arm in order:
                        answer, text, times = replay(doc, inputs, decoders[arm], arm)
                        require(digest(answer) == expected, 'restored geometry and metadata')
                        require(wire is None or text == wire, 'changed serialized bytes across experimental arms')
                        wire = text
                        row[arm] = times['total']
                        stage_rows[arm].append(times)
                    rows.append(row)
                windows.append(dict(native_window=i+1, rounds_ns=rows, pairs={a: paired(rows,a) for a in arms[1:]}))
                pooled.extend(rows)
            all_cases[f'{name}_{mode}'] = dict(windows=windows, pooled={a: paired(pooled,a) for a in arms[1:]},
                stages_ms={a:{s:median(t[s] for t in values)/1e6 for s in values[0]} for a,values in stage_rows.items()})
            print(name, mode, 'combined ms', round(paired(pooled,'both')['paired_saving_ms'],2), flush=True)

    checks = []
    for name in ('D48', 'G60', 'Assembly', 'G508'):
        revs = []
        for phase, first in (('original',3),('edited',8)):
            prefix = f'captures/sessions/{name}/native'
            cold, warm = [envelope(f'{prefix}/call_{j}/stdout.txt') for j in (first,first+1)]
            dec = OwnedDecoder()
            full = []
            for doc, before in ((cold,[]), (warm,[cold])):
                inputs = reconstruct(before, doc)
                expected = digest(inputs[0])
                answer, _, _ = replay(doc,inputs,dec,'both')
                require(digest(answer) == expected, 'first/edited restored')
                full.append(expected)
                answer['capture']['meshes'][0]['vertices'][0][0] += 77
                answer['capture']['capture_state']['revision'] = -1
                answer['coverage'].clear()
                require(digest(inputs[0]) == expected, 'source after caller mutation')
            require(full[0] == full[1], 'first and repeat after caller mutation')
            # Toggle display metadata while retaining the same geometry revision.
            changed = deepcopy(warm)
            scene = changed['result']['capture']['capture']
            scene['display_snapshot']['objects'].reverse()
            require(digest(changed) != digest(warm), 'display-only change fixture')
            inputs = reconstruct([cold], changed)
            answer, _, _ = replay(changed, inputs, dec, 'both')
            require(digest(answer) == digest(inputs[0]), 'current display propagation')
            revs.append(scene['revision'])
            checks.append([name,phase,'cold, warm, caller mutation, display-only metadata'])
        require(revs[0] != revs[1], 'same-frame geometry edit')
    return dict(workloads=all_cases, controls=checks, chunk_bytes=65536, metric='offline native delta to decoded capture')
