"""Freeze the independent 014 reviewer inputs before any formal model turn."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent/"m6_plugin_contour_evidence_013"
sys.path.insert(0,str(PRIOR))
from fixture_freeze import ROOT as OLD, pin, read, save

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-RECHECK-014")
CONTRACT = "817d6caa0b553e2389cfefd7b3379f3e9c15a536"


def verify(ref):
    if pin(ref["path"])!=ref:
        raise ValueError("Sealed upstream input changed")
    return ref


def freeze():
    public=read(OLD/"freeze/PUBLIC.json")
    sealed=read(OLD/"freeze/private/SCORING.json")
    assert verify(sealed["public"])==pin(OLD/"freeze/PUBLIC.json")
    assert verify(public["reference"])==public["reference"] and len(public["slots"])==4
    for asset in public["slots"]:
        verify(asset["blend"])
    assert public["pair_orders"]==["AB","BA","AB","BA"]
    prompt=public["prompts"]["write"]
    assert sha256(prompt["text"].encode("utf8")).hexdigest()==prompt["sha256"]
    folder=ROOT/"scoring/freeze"
    folder.mkdir(parents=True,exist_ok=False)
    published=save(folder/"PUBLIC.json",dict(contract=CONTRACT,
        source_013_public=pin(OLD/"freeze/PUBLIC.json"),fixture_manifest=verify(public["public_fixture"]),
        reference=public["reference"],camera=public["camera"],slots=public["slots"],pair_orders=public["pair_orders"],
        prompt=prompt,requested_model="gpt-5.6-sol",effort="medium"))
    hidden=save(folder/"PRIVATE.json",dict(status="frozen_pre_prompt",contract=CONTRACT,
         public=published,physical_truth=verify(sealed["physical_truth"]["holdout"]),
         healthy_contact_baseline=verify(sealed["physical_contact_baselines"]["holdout"]),
         source_013_score=pin(OLD/"scoring/recovered_001/RESULT.json"),
         rules=pin(HERE/"score_RULES.md"),case_types=sealed["cases"]))
    return published,hidden


if __name__=="__main__":
    print(freeze())
