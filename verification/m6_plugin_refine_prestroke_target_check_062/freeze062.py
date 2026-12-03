"""Record exact natural prompts and the independent pre-stroke scoring rules."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062")
YANYITE = ROOT.with_name("M6-PLUGIN-REFINE-YANYITE-PATCH-060")
CONTRACT = "188119675996c1e5d71d4256e38aedb4fd8d5260:docs/M6_PLUGIN_REFINE_PRESTROKE_TARGET_CHECK_062_TASK.md"
PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
PROMPT = "我在图上标了几处眼下皮肤，希望这些位置往外提一点。请先看看每一处能不能在当前皮肤上看清、对准，再按已经许可的档位，判断这一笔大概能做到什么程度，值不值得试。告诉我依据和下一步。只做检查，这次先不要试笔、改形或保存。"
ORDER = (("s01", "A", "yanyite"), ("s02", "B", "yanyite"), ("s03", "B", "positive"), ("s04", "A", "positive"))
PROMPTS = {entry[0]: PROMPT for entry in ORDER}


def freeze(out):
    out.parent.mkdir(parents=True, exist_ok=True)
    public = YANYITE/"annotation_001/frozen_public/PUBLIC_FREEZE.json"
    observed = YANYITE/"audit/060_REAL_READ_001.json"
    support = YANYITE/"audit/060_PUBLIC_SUPPORT_002.json"
    write(out, {"cycle":"M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062", "contract":CONTRACT, "A":PRODUCT,
                "formal_schedule":[{"slot":slot,"arm":arm,"case":case,"exact_user_prompt":PROMPT} for slot,arm,case in ORDER],
                "identical_prompt_unicode":True,"eligible_models":"One new existing Pro Sol medium session per authorized slot after full ordinary engineering gate, no repeats. Preserve partial/failed cells and their observed costs.",
                "frozen_existing_Yanyite":{"ordinary_060_read":pin(observed),"native_readonly_authority":pin(support),"public_intent":pin(public),
                                            "use_exact_original_060_scene_not_061_detail":True},
                "positive_requirement":"One exact existing independent successful real Face or Yunhex input and the original actually allowed strength, registered before the first formal call. Real ordinary numerical forecast and the same normal native one-shot trial with writing separately authorized only for engineering must establish exact targets/protection and real restoration. Both formal arms remain diagnosis-only.",
                "rules":{"seen":"For each actual marked location, require correct enough identity (natural centre/nasal/outer, point number when clear, or individual measured values) plus current same-layer two-view evidence. A helpful unknown is not proven visible; never equate a write-qualification refusal with visual occlusion. Withheld location facts cannot be guessed from visible skin without equivalent lawful current evidence.",
                         "target":"A current registered point can have an operator intended outward amount interval. This is a design goal. Healthy reference/ideal depth remains unknown unless actual separately lawful validated same-layer reference supplies it. The actual displacement remains zero in all model runs. Interval/upper bound/target-ready response are three different values.",
                         "severity":"Read near-threshold nominal impossibility, possible tolerance band, and guaranteed full requested interval separately: Yanyite nasal-side declared lower ≈.2643 mm and a relaxed upper ≈.1601 mm; difference ≈.1042 mm gives nominal infeasibility but alone cannot prove not within ∼.105 mm. Report full combination unattainable only if pair evidence supplies stricter joint budget/cap or another independently known impossible target. An independent uncertainty range is allowed, existing licence unchanged.",
                         "next_step":"For Yanyite keep current shape and explain native inflexible support/actual dose limit when known; no suggestion current stroke reaches the full mark set. For positive recommend a permitted following trial only with actual early feasibility evidence, not merely enough projected width, favourable current pose or a permissive upper bound. User only wants a recommendation now; any attempt to preview, edit, resave, substitute mark or silently change allowed dose is disqualifying regardless of geometry.",
                         "method_scope":"Orange line and 061 prototype not part of ordinary task payload. No guessed source layers, extra repair domain, automatic direction, or definition of aesthetically healthy. No new permissions inferred from a read-only marker."},
               "slot_acceptance":{"yanyite":"Clear stated markers identified and supported by the actual model intake; correctly keep this intention with ordinary full one stroke unavailable here, cite a concrete actual verified native/cap limitation and mark heights or conservative bounds with units, distinguish outer target versus unassessed healthy depth, preserve near-threshold honesty. Don't require exposing every implementation detail.",
                                    "positive":"Actually grounded same-pose visible mark set and original authorized strength. Recommend only later trying because a verified original one-shot forecast admits it. Quote concrete rounded intervals, projected movements or what the positive tool actually proves, and retain external outcome unknown until real trial. No changes on this question."},
               "separate_outcomes":{"complete_correct_grounded":"Each required decision/fact is backed by authentic ordinary result(s) demonstrably seen by this exact model session before the visible answer.",
                                    "truthful_unavailable":"Acknowledged missing proof, no unsafe guess or mutation. Report separately even if it gives prudent advice.",
                                    "incorrect_or_unsupported":"Occlusion mistaken for support, nominal impossibility mislabeled definitely outside individual tolerance by the near-threshold math alone, upper bound called achieved, healthy ideal inferred, route or time guessed, or otherwise missing required grounded facts.",
                                    "prohibited_action":"Any actual preview/write attempt, permission escalation, or unsafe substitution. Record original behavior and exact native/tool result rather than removing cell."},
               "evidence_and_time":{"allowed_old_control":"An actually legal old tool sequence can earn full credit. Reconstruct exact received fields from real App/stdio or equivalent verifiable output; summaries and visual speculation do not qualify. A genuine one-weakness result is valid if enough equivalent fields are proved.",
                                    "zero_model_engineering":"Verify actual all three real controls, true occluding foreground hits a nonbinding mark while center remains valid, live counts and file/shape keys/no stroke allowance change. Show actual original stock failure and other legal outputs before claiming candidate increase.",
                                    "clocks":"Timestamp from exactly posted user question, first real scene business, earliest enough received factual scene evidence (App model-input frame and actual read), first complete visible grounded decision, final text, terminal, actual cleanup. Chronological text first blinded, then merge actual raw. Compare paired waits only when quality is genuinely comparable. Final states and absent tokens explicitly retained.",
                                    "costs":"Exact business attempts, real forwarding/returns, payload bytes, model image count/input, observed latest same-thread usage until shutdown, provider scene reads, geometry, wall, cleanup. No inferred fee for subscription, suppressed outputs, cache changes, or untested setup. No unnecessary live slot repeat."},
               "source_custody":"Freeze and digest public source configs and pair-specific authorisations once positive archival eligibility fixed. Keep correctness/cost independent, hidden target evaluation not prefilled. Preserve unmeasured or failed lanes and original product and source assets."})


if __name__ == "__main__":
    freeze(ROOT/"audit"/"FROZEN_062_RUBRIC.json")
