"""Owner-side one-question policy for the experiment. No editor or permissions.

Only the caller evaluates the checked coordinate vectors. The callback must
return two immutable full-precision outcomes in the common basis and order.
It is never exposed as a language-model tool. A question cannot create a goal.
"""


def _result(state, reason, question, inspected):
    return dict(state=state, reason=reason, question=question, checked=tuple(inspected),
                scope="declared_alternatives_only", correct_target_known=False,
                authorization=False, trial=False, writes=0)


def select(original, other, common, responses):
    """Preserve any original meaningful preference. No silent fallback on unknown."""
    inspected = []
    if original is None:
        return _result("abstain", "no_initial_question", None, inspected)
    labels = (original,) + tuple(other)
    if not (1 <= len(labels) <= 3 and all(type(n) is str and n for n in labels)
            and len(set(labels)) == len(labels)):
        raise ValueError("invalid finite question set")
    if type(common) is not bytes or not common:
        return _result("unknown", "no_verified_common", None, inspected)
    for label in labels:
        inspected.append(label)
        pair = responses(label)
        if (type(pair) is not tuple or len(pair) != 2 or
                any(type(v) is not bytes or len(v) != len(common) for v in pair)):
            return _result("unknown", "missing_preflight", None, inspected)
        if pair[0] != pair[1]:
            reason = "different_coordinates" if label == original else "original_both_common"
            return _result("ask_once", reason, label, inspected)
        if pair[0] != common:
            return _result("unknown", "shared_nonbaseline_outcome", None, inspected)
    return _result("abstain", "all_implemented_answers_common", None, inspected)
