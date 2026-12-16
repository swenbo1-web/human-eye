"""Exact weight events under a restricted binary32 relative shape-key model.

A basis and its stored target are inside [1/8,1/4) metre. Both are exact
multiples of 2^-26. Only one key is evaluated at a time. No modifiers.
No inference about the real implementation until compared to host reads.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from integer_surface import need
from slider import Interval, TICK_MM

ONE = 0x3f800000
UNITS = 1 << 26


def weight(code):
    need(type(code) is int and 0 <= code <= ONE)
    return unpack("<f", pack("<I", code))[0]


def code(w):
    need(0 <= w <= 1)
    return unpack("<I", pack("<f", w))[0]


def round32(x):
    return unpack("<f", pack("<f", x))[0]


def at_least(num, den, above=False):
    """First positive normal binary32 value >= num/den, or > if above."""
    need(0 < num < den)
    e = num.bit_length()-den.bit_length()
    if num << (-e) < den:
        e -= 1
    need(-126 <= e < 0)
    m, r = divmod(num << (23-e), den)
    # Carry out of the implicit bit naturally increments the biased exponent.
    return ((e+126) << 23)+m+int(above or r != 0)


def transition(base, distance, j, fused=False):
    """First weight at which the absolute code displacement becomes j+1.

    On a weight times a signed integer lift, the next outer half-step is a
    float with even mantissa. In separate operations, move the boundary down
    or up by half the inner ULP. The binade boundary at magnitude .5 is special.
    """
    need(0 <= j < distance <= 40266 and 1 << 23 <= base < 1 << 24)
    inclusive = (base+j) & 1
    t = (2*j+1) << 25
    if not fused:
        half = (1 if inclusive else 2) if j == 0 else 1 << (j.bit_length()+1)
        t += -half if inclusive else half
    return at_least(t, distance << 26, not inclusive)


def ticks_at(base, difference, bits, fused=False):
    # 24-bit weight times <=16-bit integer is exact in binary64. The final
    # addition near a half-step also fits. Far below .5 the outer result is
    # exactly zero. For fused, use an integer ratio to avoid even that premise.
    w = weight(bits)
    if fused:
        return round(F(w)*difference+base)-base
    return round(base+round32(w*difference))-base


def event_ranges(base, distance, start, stop, fused=False):
    """All transitions between start (inclusive) and stop (inclusive)."""
    if distance == 0:
        return range(0)
    first = ticks_at(base, distance, start, fused)
    last = ticks_at(base, distance, stop, fused)
    return range(first, last)


def encoded(gate, z, values):
    result = []
    for b, v in zip(z, values, strict=True):
        origin, steps = F(b)*UNITS, F(v)/TICK_MM
        need(origin.denominator == steps.denominator == 1)
        o, d = int(origin), int(steps)
        need(1 << 23 <= o < 1 << 24 and 1 << 23 <= o+d < 1 << 24 and abs(d) <= 40266)
        result.append((o, d))
    need(len(result) == gate.n)
    return result


def events(start, stop, streams, relevant, fused=False):
    """A complete partition for vertices of every face not canceled identically."""
    changes = {start, stop+1}
    for codes in streams:
        for j in relevant:
            base, d = codes[j]
            for count in event_ranges(base, abs(d), start, stop, fused):
                t = transition(base, abs(d), count, fused)
                need(start < t <= stop)
                need(ticks_at(base, abs(d), t-1, fused) == count)
                need(ticks_at(base, abs(d), t, fused) == count+1)
                changes.add(t)
    ordered = sorted(changes)
    return [(a, b-1) for a, b in zip(ordered, ordered[1:])]


def displacement(codes, t, fused=False):
    return [ticks_at(base, delta, t, fused)*(1000./UNITS) for base, delta in codes]


def complete(gate, z, answer, common, selected, *, fused=False):
    """Classify every weight. Stronger-than-necessary checks may reject a case.

    The middle band is certified analytically. The prefix and suffix below
    are checked on all representable states. Unchanged faces cancel exactly
    for both comparisons. Motion/slope and endpoint rules hold independently.
    """
    proof = Interval(gate, z, answer, common, selected)
    band = proof.interval()
    need(band is not None and proof.slope)
    left, right = [code(v) for v in band]
    need(F(weight(left)) == band[0] and F(weight(right)) == band[1])
    affected = {j for i in proof.active for j in gate.faces[i]}
    streams = [encoded(gate, z, v) for v in (answer, common)]
    record, failed, anchors = [], [], {0, ONE, left, right}
    for lo, hi in ((0, left-1), (right+1, ONE)):
        if hi < lo:
            continue
        spans = events(lo, hi, streams, affected, fused)
        for u, v in spans:
            b, c = (displacement(seq, u, fused) for seq in streams)
            verdict = gate.check(b, selected, c)
            need(not (set(verdict)-{"wrong_mean", "wrong_rms"}))
            if verdict:
                if failed and failed[-1][1]+1 == u and failed[-1][2] == verdict:
                    failed[-1][1] = v
                else:
                    failed.append([u, v, verdict])
            record.append([u, v, verdict])
        for i in (0, len(spans)//2, -1):
            a, b = spans[i]
            anchors.update([a, b, min(ONE, b+1)])
    checked = sum(b-a+1 for a, b, _ in record)
    need(checked+right-left+1 == ONE+1)
    for a, b, _ in failed[:2]+failed[-1:]:
        anchors.update([max(0, a-1), a, (a+b)//2, b, min(ONE, b+1)])
    raw = json.dumps(record, separators=(",", ":")).encode("ascii")
    return dict(assumption="fused" if fused else "two_rounds", continuous_codes=[left, right],
                additional_states=len(record), failed_ranges=failed, check_sha256=sha256(raw).hexdigest(),
                adverse_codes=sum(b-a+1 for a, b, _ in failed), anchors=sorted(anchors),
                covers_all=not failed)
