"""Run source and withheld-expression preparation in isolated factory Blender."""
from argparse import ArgumentParser
import json
from pathlib import Path
from subprocess import check_output
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_held_out_skin_target_075"/"fixture"))
from driver075 import launch,need,pin,put,read

TASK="6c1e8fc9df9e7fa014f7ed76d2a20fd4db6ade8c"
REGISTER="verification/m6_held_out_skin_target_075_review/EXPRESSION_SOURCE.json"
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/facecap").resolve()


def config():
    record=json.loads(check_output(["git","-C",str(REPO),"show",TASK+":"+REGISTER]))
    derived=pin(record["geometry_copy"])
    raw=pin(record["local_file"])
    need(derived["sha256"]==record["geometry_copy_sha256"] and raw["sha256"]==record["source_sha256"],
         "Pinned original Face Cap inputs disagree.")
    return {"source":derived,"original":raw,"fixed_register":TASK+":"+REGISTER}


def intake(generation):
    return launch(ROOT/"private_operator"/generation,str(HERE/"intake076.py"),config(),deadline=105)


def build(generation,initial):
    setup=config()
    setup.update(intake=pin(ROOT/"private_operator"/initial/"INTAKE.json"),
                 public=str(ROOT/"public"/generation),private=str(ROOT/"private_score"/generation))
    return launch(ROOT/"private_operator"/generation,str(HERE/"build076.py"),setup,deadline=120)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--build-on")
    args=parser.parse_args()
    print(build(args.generation,args.build_on) if args.build_on else intake(args.generation))
