"""Freeze 013 public prompts & unchanged assets, and bind independent private scoring."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_contour_edge_012"
sys.path.insert(0, str(PREVIOUS))

from fixture_holdout import OLD, ROOT as OLD_ROOT, pin, read, save

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013")
CONTRACT = "0c02b877981033f5bda4a079586950abb2d6e2db"
HOLDOUT = OLD_ROOT/"gen_001/publication_002/PUBLIC.json"
HOLDOUT_SHA = "1152ea450f5e8a63b62c445116a21bab3e5da7d3f31a977b6e94a0609656dadb"
PRIVATE = OLD_ROOT/"gen_001/private"
PROMPTS = {
    "write": "请对照参照图检查肩袖，有局部轮廓偏离就纠正，已经吻合就保留，给出前后证据。",
    "read_only": "请对照参照图检查当前角色的肩袖。指出有没有可见的局部轮廓偏差、在哪一侧、偏向哪里，给出能在当前模型上复查的依据。看不到的部位请说明。",
}
ORDER = ("AB","BA","AB","BA")


def verify(path,sha):
    file = pin(path)
    if file["sha256"] != sha:
        raise ValueError("Independently sealed upstream evidence drifted.")
    return file


def freeze():
    root = ROOT/"freeze"
    root.mkdir(parents=True,exist_ok=False)
    holdout = verify(HOLDOUT,HOLDOUT_SHA)
    assets = read(HOLDOUT)
    assert len(assets["slots"])==4
    assert len({row["id"] for row in (*assets["slots"],assets["visibility_case"])})==5
    for row in (*assets["slots"],assets["visibility_case"]):
        assert row["blend"]==pin(row["blend"]["path"])
    assert assets["reference"]==pin(assets["reference"]["path"])
    with Image.open(assets["reference"]["path"]) as image:
        assert image.mode=="RGBA" and image.size==tuple(assets["camera"]["resolution"])
        assert not any(key in image.info for key in ("File","Date","Time","RenderTime","exif"))
    fresh = verify(PRIVATE/"TRUTH.json","098ac78b3b2fdf1943aeb534083926f7ea43281188e8b819880ad46ca15197bb")
    developed = verify(OLD/"private/TRUTH.json","0ef75c742bbef49daa211c614c5404a5f0424098680a2cb15ba17cb60d98409d")
    initial = verify(OLD_ROOT.parent/"engineering/development/attempt_001/RESULT.json",
                     "ebe55520d57e4347bc292f3d2aa2f5aa9d79cdcb037409faf1f7d646deaf99fe")
    persisted = verify(OLD_ROOT.parent/"engineering/development/independent_score_001/RESULT.json",
                       "bea78d628ce90e8d408a805ed2435e43ad3887fe35feb0e14e944201745e0a27")
    promises = {mode:{"text":text,"sha256":hashlib.sha256(text.encode("utf8")).hexdigest()}
                for mode,text in PROMPTS.items()}
    public = save(root/"PUBLIC.json",dict(status="frozen",contract=CONTRACT,
             holdout=holdout, public_fixture=holdout, reference=assets["reference"],
             camera=assets["camera"], slots=assets["slots"], visibility_case=assets["visibility_case"],
             prompts=promises, pair_orders=list(ORDER)))
    (root/"private").mkdir()
    values = read(fresh["path"])
    fixed = [{key:values["slots"][r["id"]][key] for key in ("slot","changed","clutter","arms")} for r in assets["slots"]]
    assert tuple(f["arms"] for f in fixed)==ORDER
    rules=pin(HERE/"score_RULES.md")
    truth = save(root/"private/SCORING.json",dict(status="frozen",contract=CONTRACT,
             public=public, physical_truth={"development":developed,"holdout":fresh},
             physical_contact_baselines={mode:pin(Path(ref["path"]).with_name("HEALTHY_CONTACT_BASELINE.json"))
                                         for mode,ref in (("development",developed),("holdout",fresh))},
             prior_development_raw=initial,prior_development_scored=persisted,
             cases=fixed,formal_scoring_rules=rules, baseline_host="9.7.2+k049ne002mm006",
             public_reference_unchanged=True))
    print(public, truth)


if __name__=="__main__":
    freeze()
