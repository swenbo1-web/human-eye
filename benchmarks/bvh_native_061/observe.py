"""Time only the two pinned 060 Python function bodies in an isolated field service."""
import atexit
import json
from pathlib import Path
import runpy
import sys
from time import perf_counter_ns


def main():
    output, launcher = map(Path,sys.argv[1:3])
    entry = runpy.run_path(str(launcher))
    proof = entry['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0,proof['module_root'])
    identity,_ = entry['verify_imported_runtime'](proof)
    from human_eye_plugin import surface_geometry, surface_proximity
    functions = {surface_geometry._bvh_from_flat_bounds.__code__:'tree',
                 surface_proximity.measure_surface_proximity.__code__:'pair'}
    monitor = sys.monitoring
    slot = 3
    monitor.use_tool_id(slot,'bvh-cost-sample')
    starts,events = {},[]

    def begin(code,offset):
        starts[code] = perf_counter_ns()

    def end(code,offset,value):
        stop = perf_counter_ns()
        kind = functions[code]
        route = value['work']['solver_path'] if kind == 'pair' else None
        events.append((kind,starts.pop(code),stop,route))

    monitor.register_callback(slot,monitor.events.PY_START,begin)
    monitor.register_callback(slot,monitor.events.PY_RETURN,end)
    for code in functions:
        monitor.set_local_events(slot,code,monitor.events.PY_START|monitor.events.PY_RETURN)

    def finish():
        monitor.free_tool_id(slot)
        output.write_text(json.dumps(dict(source=identity['source_sha256'],events=events,open_calls=len(starts))),
                          encoding='utf-8')
    atexit.register(finish)
    return entry['main'](sys.argv[3:])


if __name__ == '__main__':
    sys.exit(main())
