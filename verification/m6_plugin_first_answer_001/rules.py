"""Freeze the timing and evidence interpretation before launching any formal prompts."""
from study import RAW, pin, save


if __name__ == "__main__":
    print(save(RAW / "SCORING_RULES.json", {
        "scope": pin(RAW / "SCOPE.json"),
        "order_source": "actual app/relay calls in the same thread and turn; exclude all initialization",
        "first_call": "first actual scene request, plus any observed earlier upstream rejected attempt preserved explicitly",
        "enough_evidence": "client receipt of grounded true scene evidence for correct target, exact precision and all winners with full coverage; primary time is original app item delivery linked to the real reply, not stderr or relay send",
        "alternative_path": "native, scan, or multiple legitimate reads can qualify when evidence suffices for the exact entire task; document supporting artifact chain and time of final needed read",
        "controls": {
            "local": "resolve the geometric referent from actual current evidence before crediting an exact nearest answer; focused clarification permitted only for an actual ambiguity",
            "partial": "correct best known object(s) and distance and truthful unresolved coverage that could alter the result; never require a false global winner",
        },
        "first_visible": "earliest prefix of an exactly reconstructable visible assistant message with semantically complete correct answer and sufficient evidence by that time; otherwise no timestamp",
        "final_answer": "actual app-server visible final item completed, with the entire turn terminal separately retained",
        "numerical_matching": "requested 0.001 millimetre display; equivalent units accepted; use original face identity and verified live scope; harmless binary64 last bit tolerated under fixed 1e-12 relative or 1e-14 m absolute at tool evidence comparison",
        "missing": "allocated missing/failed slots remain in fixed denominators and cannot count as faster or earlier; no substitution",
        "quality": "judge anonymized final text separately from arms and timing; then bind actual evidence",
    }))

