"""Run the fixed native fold kernel in a privately opened read-only v7 process."""
import argparse
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("module_root",type=Path)
    args=cli.parse_args(sys.argv[sys.argv.index("--")+1:])
    load=spec_from_file_location("regional_fold065",args.module_root/"human_eye_plugin/regional_fold065.py")
    module=module_from_spec(load)
    load.loader.exec_module(module)

    config=json.loads(args.input.read_bytes())
    scene=bpy.context.scene
    source=Path(bpy.data.filepath).resolve(strict=True)
    expected=config["source"]["sha256"]
    before=(scene.frame_current,scene.frame_subframe)
    if digest(source)!=expected:
        raise ValueError("Wrong native v7 bytes")
    result=module.diagnose({"case":config["ordinary_case"],"deadline_ns":perf_counter_ns()+90_000_000_000})
    after=(scene.frame_current,scene.frame_subframe)
    if digest(source)!=expected or before!=after:
        raise ValueError("Worker did not leave same original v7 file/pose")
    with args.output.open("x",encoding="utf8") as stream:
        json.dump({"source_sha256":expected,"source_again_sha256":digest(source),"literal_frame_before_after":[before,after],
                   "native":result},stream,ensure_ascii=False,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
