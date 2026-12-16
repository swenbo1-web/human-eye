"""Check the pre-existing, redacted M4 score only. Do not load its attachments."""
from hashlib import sha256
from pathlib import Path
import json
import sys


def recalc(sc):
    cases = sc["cases"]
    totals = {}
    details = {}
    for arm in ("v2","live"):
        count = [0,0,0]
        reads = [0,0]
        for tag, pair in cases.items():
            peak = pair["peak_mm"]
            shot = pair[arm]
            reads = [a+b for a,b in zip(reads,shot["calls"])]
            if peak == 0:
                if arm == "live":
                    assert shot["calls"] == [2,0] and not shot["measured"]
                continue
            d = shot["signed_delta_mm"]
            hits = [p*peak > 0 and abs(p) > .008 and 2*abs(p) >= abs(peak) for p in d]
            assert len(d) == 5 and hits == shot["meets"]
            stats = [hits[2], any(hits), any(x and y for x,y in zip(hits,hits[1:]))]
            assert stats == [shot[k] for k in ("primary","any","adjacent")]
            details.setdefault(tag,{})[arm] = "".join("1" if flag else "0" for flag in hits)
            count = [a+int(b) for a,b in zip(count,stats)]
        totals[arm] = dict(primary_any_adjacent=count, m4_m6=reads)
    return dict(cases=len(cases), changed=len(details), detail=details, counts=totals)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("python -IB m4_score.py SCORE.json")
    data = Path(sys.argv[1]).read_bytes()
    assert sha256(data).hexdigest() == "b66267f7da3a4e46c1dec7762bf40e79528bb163cfed627f0767dfa95af7c295"
    print(json.dumps(recalc(json.loads(data)), sort_keys=True))
