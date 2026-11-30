"""Seal reconciled stream markers after both independent neutral readings exist."""
from __future__ import annotations

import argparse
from pathlib import Path
from review020 import JUDGMENTS, PUBLIC, KEYS, READERS, need, read, save, visible

MARKERS = ("first_decision", "full_layers", "complete")
LABELS = ("first_full_grounded", "final_grounded", "mixed_first_omission", "wrong_operation",
          "single_factor_overclaim", "normal_false_adjust", "hidden_false_certainty")
RELATIONS = {"same_sentence", "next_sentence", "later", "not_observed", "no_initial_decision"}


def record(marks):
    JUDGMENTS.mkdir(exist_ok=True)
    for record in marks:
        uid = record["id"]
        need(uid.startswith("r") and len(uid) == 15 and all(c in "0123456789abcdef" for c in uid[1:]),
             "Unregistered blind identifier")
        need((KEYS / (uid + ".json")).is_file(), "Missing blind binding")
        packet = read(PUBLIC / (uid + ".json"))
        for reader in ("reader_01", "reader_02"):
            need(read(READERS / reader / (uid + ".json"))["id"] == uid, "Missing independent reading")
        need(all(key in record for key in (*MARKERS, *LABELS, "layer_timing_relation"))
             and all(type(record[key]) is bool for key in LABELS)
             and record["layer_timing_relation"] in RELATIONS, "Invalid complete adjudication")
        elapsed = [visible(packet, record.get(key)) for key in MARKERS]
        exists = [t for t in elapsed if t is not None]
        need(exists == sorted(exists), "Decision chronology changed")
        need(not record["first_full_grounded"] or elapsed[0] is not None and elapsed[1] is not None,
             "A complete first claim lacks stream markers")
        need(not record["final_grounded"] or elapsed[2] is not None and packet["final"] is not None,
             "A grounded final is missing")
        save(JUDGMENTS / (uid + ".json"), record)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("batch", type=Path)
    record(read(cli.parse_args().batch))
