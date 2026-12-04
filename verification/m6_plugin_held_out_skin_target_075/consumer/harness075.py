"""Mount the ordinary App client, keep its native RPC, and retain the real model wire."""
from contextlib import contextmanager
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_continuous_surface_stroke_074"/"consumer"))
import app074 as prior

import relay075 as relay


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/consumer")
host, model, APP, ARCHIVE, TOOL, SERVER = prior.host, prior.model, prior.APP, prior.ARCHIVE, prior.TOOL, prior.SERVER
need, pin, put, read, stream = prior.need, prior.pin, prior.put, prior.read, prior.stream
CAP = 12
WINDOW_NS = 300_000_000_000


def decode(result):
    try:
        return ARCHIVE.body(result)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def route(leaf, work, source, product, config, operations):
    wire = leaf/"service_wire"
    wire.mkdir()
    ledger = APP.SERVICE.SETUP.new(leaf/"BUDGET.sqlite",leaf.name,CAP)
    relay.inherited.init(ledger)
    python = ARCHIVE.scene.product.BASE.PYTHON
    settings = leaf/"SERVICE_WIRE.json"
    put(settings,{"server":SERVER,"root":str(wire),"ledger":str(ledger),"cwd":str(source),
                  "downstream":[str(python),"-B","-X","utf8","-m","human_eye_plugin.production_server",
                                "--config",str(config)],
                  "environment":{key:"1" for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS",
                                                     "NUMEXPR_NUM_THREADS")},
                  "read_only_operations":sorted(operations)})
    binding = leaf/"LAUNCH_BINDING.json"
    put(binding,{"routes":{SERVER:relay.command(work,settings,python)},"ordinary":product,
                 "scope":str(leaf),"config":pin(config)})
    return binding,ledger


@contextmanager
def ordinary(leaf, source, product, config, operations, result):
    app = ledger = None
    result["calls"] = []
    try:
        work=leaf/"work"
        work.mkdir()
        binding,ledger=route(leaf,work,source,product,config,operations)
        app=host.prior.earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
        opened, tools=host.prior.open_model(app,binding,leaf)
        result["opened"]=opened
        need(len(tools)==7 and TOOL in tools,"Actual ordinary App tool directory differs")
        relay.inherited.bind_operator(ledger,opened["thread_id"])

        def ask(tag,tool,args):
            grant=relay.grant(ledger,tool,args,operations)
            raw=ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,args,result["calls"])
            body=decode(raw)
            put(leaf/(tag+".json"),{"request":args,"grant":grant,"reply":raw,"body":body})
            return raw,body

        yield ask,app,opened,tools,ledger
    finally:
        host.prior.earlier.close(leaf,app,ledger,result)


def turn_once(leaf, app, opened, tools, ledger, owner, frozen):
    need(frozen["model"]==model.MODEL and frozen["effort"]==model.EFFORT and model.WINDOW_NS==WINDOW_NS
         and host.CAP==CAP,"Pinned ordinary Pro or request limit was changed")
    with patch.multiple(model,PROMPT=frozen["prompt"],relay=relay):
        return model.formal_turn(leaf,app,opened,ledger,tools,owner)


def model_submissions(leaf,allowed):
    path=leaf/"app_protocol/TX.jsonl"
    sent=[obj["params"] for _,obj in stream(path) if obj.get("method")=="turn/start"] if path.is_file() else []
    need(len(sent)<=int(allowed is not None),"Repeated formal dispatch or model in a zero-turn check")
    if sent:
        sent,=sent
        need(sent["input"]==[{"type":"text","text":allowed["prompt"],"text_elements":[]}]
             and sent["model"]==allowed["model"] and sent["effort"]==allowed["effort"],"The actual model prompt changed")
        return 1
    return 0


def native_calls(leaf):
    for route in sorted((leaf/"service_wire").glob("*/IN.jsonl")):
        pending={row["id"]:row["params"] for _,row in stream(route) if row.get("method")=="tools/call"}
        for _,row in stream(route.with_name("OUT.jsonl")):
            if row.get("id") in pending:
                raw=row.get("result") or {}
                yield pending[row["id"]],decode(raw),raw


def host_environment():
    now = perf_counter_ns()
    need(model.MODEL=="gpt-5.6-sol" and model.EFFORT=="medium","Default model changed")
    return {"model":model.MODEL,"effort":model.EFFORT,"tool_budget":CAP,"absolute_window_ns":WINDOW_NS,
            "sandbox":"read-only","paid_api":False,"models_so_far":0,"frozen_at_ns":now}
