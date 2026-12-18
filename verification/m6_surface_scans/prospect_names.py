"""Original ticket uses case/stream. The frozen constructor parameters are key/arm."""
import prospect_protocol as pc

original=pc.message


def named(call,case,stream,step,source,previous,ids):
    return original(call,case,stream,step,source,previous,ids)


def install():
    if pc.message is not named:
        assert pc.message is original
        pc.message=named
