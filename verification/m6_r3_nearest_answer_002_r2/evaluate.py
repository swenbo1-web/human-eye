"""Run the frozen 002 evaluator after the R2 formal answers are sealed."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from freeze import HERE, PRIOR, RAW, read, save, verify

EVALUATOR = HERE.parent / "m6_r3_nearest_answer_002"
sys.path.insert(0, str(EVALUATOR))
import grade as frozen_grade


def input_bridge(path):
    """The old evaluator reads the original, identical question plan."""
    if Path(path) == RAW / "STUDY_PLAN.json":
        return read(PRIOR / "STUDY_PLAN.json")
    return read(path)


def sealed_input():
    stage = RAW / "runtime/formal_001/SEALED_ANSWERS.json"
    d = read(stage)
    if d["phase"] != "formal":
        raise ValueError("expected sealed R2 formal stage")
    scope = read(RAW / "SCOPE.json")
    verify(scope["original_question_plan"])
    return Path(verify(d["blind_index"])["path"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "reduce"))
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()

    # Redirect outputs and the historical question-plan read only.
    frozen_grade.RAW = RAW
    frozen_grade.read = input_bridge
    frozen_grade.save = save
    source = sealed_input()
    if args.action == "prepare":
        print(frozen_grade.assess(source))
    else:
        if not args.grades or not args.grades.resolve().is_relative_to((RAW / "evaluator").resolve()):
            raise ValueError("requires immutable R2 blinded verdicts")
        print(frozen_grade.reduce_cost(source, args.grades))


if __name__ == "__main__":
    main()

