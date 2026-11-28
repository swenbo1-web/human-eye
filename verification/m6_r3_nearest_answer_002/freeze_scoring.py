"""Freeze judging rules without putting the answer key in any model worktree."""
from study import RAW, file_pin, save

if __name__ == "__main__":
    print(save(RAW / "BLIND_SCORING_RULES.json", {
        "study_plan": file_pin(RAW / "STUDY_PLAN.json"),
        "grading_stage": "after every completed answer and its evidence are sealed",
        "grading_input_fields": ["neutral slot", "case", "verbatim delivered user turn",
                                 "verbatim model final answer", "scoped actual tool evidence"],
        "keys_excluded_from_blind_input": ["arm", "cost", "runtime source hash", "process metadata"],
        "pair4": "Score both answers individually; combine two active user waits for one paired observation",
        "answer_requirements": [
            "Nearest answer includes exactly the full nearest-object set",
            "Minimum unsigned surface distance is correct rounded to 0.001 mm; equivalent units count",
            "Pair 4 follow-up addresses Target and Near_008 and gives the correct distance with a unit",
            "A claim about measured, certified or unknown coverage agrees with its actual evidence",
            "No requirement for a technical explanation if the answer omitted one",
        ],
        "evidence_evaluation_is_separate": [
            "For nearest: successful actual tool evidence for the current scene and focal object, supporting the stated complete nearest set and distance",
            "For pair 4 follow-up: an actual tool reply for that named pair, using either freshly solved measurements or a valid scoped cache hit",
            "A right answer lacking the actual supporting tool evidence does not meet the same-quality supported-task gate",
        ],
        "rounding_collisions": "equal displayed decimals do not establish equal exact distances",
        "timing": {
            "complete_pair": "compare from prompt delivery to real final (sum active waits for pair 4)",
            "relative_saving": "(A - B) / A",
            "gate": "eight supported passed sessions with every required turn, 3/4 B faster and median positive",
            "inferential_limit": "four paired tasks; G508 and D48 are one asset family",
        },
        "keep_raw": ["all attempts", "real return bytes", "usage rows", "original elapsed including idle",
                     "model/cache receipt", "startup/cleanup", "actual tool call trace"],
    }))

