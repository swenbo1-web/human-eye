"""Postflight: join model input, actual wait frames, and the final user's literal links."""
from collections import Counter
from unittest.mock import patch
from app104 import ROOT, CONSUMER, PLAN, read, need
import score103 as scoring
import readback103 as original


def score_file(slot):
    return CONSUMER/"m001"/slot/"NATURAL_104_SCORE.json"


def read104(path):
    if path.name=="NATURAL_103_SCORE.json":
        return read(score_file(path.parent.name))
    return read(path)


def audit():
    plan=read(PLAN)
    results=[]
    identities=set()
    for i in (0,1):
        with patch.multiple(scoring,ROOT=ROOT,PLAN=PLAN,CONSUMER=CONSUMER,score_file=score_file):
            scoring.run(i)
        with patch.multiple(original,CONSUMER=CONSUMER,read=read104):
            row,ids=original.inspect(i,plan)
        need(not identities.intersection(ids),"Shared identities across formal slots")
        identities.update(ids)
        results.append(row)
    total=dict(sum((Counter(x["usage"]) for x in results),Counter()))
    (ROOT/"intake").mkdir(exist_ok=True)
    scoring.store(ROOT/"intake/CLIENT_READBACK.json",dict(cases=results,total=total))
    print(total)


if __name__=="__main__":
    audit()
