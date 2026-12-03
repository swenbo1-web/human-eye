"""Keep the ordinary seven routes while restricting new seam qualification to reads."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_coarse_eye_cause_071"/"consumer"))
import relay071 as prior


TOOL, inherited = prior.TOOL,prior.inherited
READS = {"diagnose_coarse_eye","diagnose_visible_seam"}


def command(work, config, python):
    route = prior.command(work,config,python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def allowed(params):
    args = params.get("arguments")
    if params.get("name") == TOOL:
        return type(args) is dict and args.get("op") in READS
    return inherited.old.read_only(params)


def grant(ledger,tool,args):
    if tool == TOOL and args.get("op") not in READS:
        raise ValueError("visible_seam_ordinary_qa_read_only")
    with patch.object(prior,"OP",args.get("op")):
        return prior.grant(ledger,tool,args)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config",required=True,type=Path)
    args = cli.parse_args()
    spec = json.loads(args.config.read_bytes())
    if spec.pop("formal_preview_allowed",False) is not False:
        raise ValueError("visible_seam_model_write_not_authorized")
    with patch.object(inherited,"formal_read",allowed):
        inherited.old.ordinary.admit = inherited.request
        inherited.old.ordinary.denials = inherited.denials
        raise SystemExit(inherited.old.ordinary.relay(spec))
