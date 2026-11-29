"""Bind the independent reader's exact phrase and evidence choices to recorded raw frames."""

from __future__ import annotations

import argparse
from pathlib import Path

from score_collect import RESULTS
from fixture_freeze import read, save, pin
from fixture_score import checked


def proof_for(packet,index):
    matches=[proof for proof in packet["proofs"] if proof["items"]==index]
    if len(matches)!=1:
        raise ValueError(f"{packet['slot']} chosen evidence is not unique: {index!r}")
    return matches[0]


def stream_binding(packet,fragment,proof,supplied_item=None):
    for row in packet["streams"]:
        if not row["exact_stream"] or supplied_item not in (None,row["id"]):
            continue
        prefix=""
        for delta in row["deltas"]:
            was_present=fragment in prefix
            prefix+=delta["delta"]
            if not was_present and fragment in prefix and delta["at_ns"]>=proof["time_ns"]:
                return dict(item=row["id"],offset=delta["offset"],exact_prefix=prefix,
                            raw_visible_ns=delta["at_ns"])
    raise ValueError(f"{packet['slot']} phrase is absent from the exact post-proof user stream: {fragment!r}")


def exact_grade(packet,choice):
    grade={**choice}
    fragment=grade.pop("first_exact_fragment",None)
    item=grade.pop("first_exact_fragment_item",None)
    if grade.get("decision_correct"):
        proof=proof_for(packet,grade["proof_items"])
        if fragment:
            grade["first_visible"]=stream_binding(packet,fragment,proof,item)
        elif not grade.get("timing_limit"):
            raise ValueError(f"{packet['slot']} no exact phrase or explicit timing limitation")
    mistake=grade.pop("first_signed_error_fragment",None)
    if mistake:
        proof=proof_for(packet,grade["proof_items"])
        grade["first_visible_signed_error"]=stream_binding(packet,mistake,proof)
    if grade.get("final_answer_correct"):
        streams=packet["streams"]
        final=[row for row in streams if row["phase"]=="final_answer"] or [row for row in streams if row["phase"] is None]
        if not final:
            raise ValueError(f"{packet['slot']} no final answer")
        grade["exact_final"]=final[-1]["text"]
    return grade


def main(folder,selector):
    index=folder/"packets/RESULT.json"
    packets={row["slot"]:row for p in read(index)["slots"] if (row:=read(checked(p)))}
    observed=read(selector)
    if set(packets)!=set(observed):
        raise ValueError("Provide a definite independent review of every original slot")
    grades={slot:exact_grade(packet,observed[slot]) for slot,packet in packets.items()}
    return save(folder/"SEMANTIC_REVIEW.json",dict(status="scored",packets=pin(index),
        manual_selection=pin(selector),slots=grades))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=RESULTS)
    cli.add_argument("--selector",type=Path,required=True)
    opts=cli.parse_args()
    print(main(opts.out,opts.selector))
