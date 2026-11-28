"""Symmetric Python3.12 terminal observation, without source/Work changes."""
from __future__ import annotations
from fractions import Fraction
import sys


def exact_json(value):
    if isinstance(value, Fraction):
        return {'rational': str(value)}
    if isinstance(value, (tuple, list)):
        return [exact_json(v) for v in value]
    if isinstance(value, dict):
        return {str(k): exact_json(v) for k, v in value.items()}
    return value


class NativeReturn:
    def __init__(self, function):
        self.function, self.rows, self.tool = function, [], None

    def __enter__(self):
        if not hasattr(sys, 'monitoring'):
            raise RuntimeError('Python312_monitoring_unavailable')
        mon = sys.monitoring
        self.tool = next((i for i in (4, 3, 5, 1, 2, 0) if mon.get_tool(i) is None), None)
        if self.tool is None:
            raise RuntimeError('no_unused_monitoring_tool_ID')
        mon.use_tool_id(self.tool, 'm6_pair_parallel_native_return')

        def returned(code, instruction_offset, value):
            # This local event runs in the returning original Python frame.
            frame = sys._getframe(1)
            if code is not self.function.__code__ or frame.f_code is not code:
                raise RuntimeError('terminal_frame_identity_mismatch')
            pair = frame.f_locals.get('best_pair')
            if pair is None:
                raise RuntimeError('terminal_native_pair_unavailable')
            self.rows.append({'native_pair': exact_json(pair), 'integer_best': exact_json(value)})

        try:
            mon.register_callback(self.tool, mon.events.PY_RETURN, returned)
            mon.set_local_events(self.tool, self.function.__code__, mon.events.PY_RETURN)
        except BaseException:
            mon.free_tool_id(self.tool)
            raise
        return self

    def __exit__(self, *exc):
        mon = sys.monitoring
        mon.set_local_events(self.tool, self.function.__code__, 0)
        mon.register_callback(self.tool, mon.events.PY_RETURN, None)
        mon.free_tool_id(self.tool)
