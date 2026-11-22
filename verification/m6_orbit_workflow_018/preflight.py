"""Validate both real stdio arms against independent non-model v0 fixtures."""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native import CYCLE, HERE, PRIVATE, artifact, read, write
from bridge import prepare
from bridge_client import Client, verify_image_response

NATIVE_PYTHON = """
import numpy as np
assert len(I_ids)==170 and len(source_ids)==28318
assert G['eye_anchors'].shape==(2,3)
assert G['mirror_plane_normal'].shape==(3,)
fixed = np.asarray(G['front_direction'])
displacement = np.zeros((len(I_ids),3))
displacement[len(I_ids)//2] = 0.00004 * fixed
print(save_edit(I_ids,displacement,mode='displacements_world'))
"""


def require(client,name,**args):
    info,response=client.tool(name,**args)
    if response.get("isError"):
        raise RuntimeError(name+"_real_stdio_failed; inspect owned evidence")
    return info


def check(route, folder):
    source=PRIVATE/"shared"
    session=folder/"session"
    audit=folder/"bridge"
    step=time.perf_counter()
    prepare(source,session,HERE/"adapter.py")
    prep=time.perf_counter()-step
    with contextlib.closing(Client(source,session,audit,route=route,
                                   adapter=HERE/"adapter.py",max_tool_calls=16)) as cli:
        require(cli,"images")
        delivery=verify_image_response(audit/"tool_01")
        state=require(cli,"state")
        inspect=require(cli,"inspect")
        if route=="m6":
            proposed=require(cli,"m6_preview")
            ident=proposed["payload_id"]
        else:
            executed=require(cli,"execute_python",code=NATIVE_PYTHON)
            ident=executed["created_payloads"][0]["payload_id"]
        before=artifact(session/"state.json")
        require(cli,"preview",payload_id=ident)
        displayed=verify_image_response(audit/"tool_05")
        if before!=artifact(session/"state.json"):
            raise ValueError("preview_changed_saved_state")
        committed=require(cli,"submit_edit",payload_id=ident,expected_version=0,operation_id="test_one")
        final=require(cli,"save_readback")
    state_after=read(session/"state.json")
    actual=state_after["operations"][0]["public"]["technical"]
    checks=dict(initial_version=state["version"]==0, initial_four_real_png=delivery["count"]==4,
        same_editable_visible_to_tools=inspect["geometry"]["editable"]==170,
        candidate_two_actual_views=displayed["count"]==2,
        real_saved_version=committed["version"]==1 and final["version"]==1,
        independent_readback=final["independently_reopened"],
        coordinate_topology_uv_material_texture_and_native_normals=all(actual["checks"].values()),
        some_nonzero_native_movement=actual["changed_points"]>0,
        saved_does_not_change_original_assets=actual["outside_changed_points"]==0)
    return dict(checks=checks,tools=cli.tools,wall_s=time.perf_counter()-step,
        session_preparation_wall_s=prep,audit=str(audit),saved_technical=actual,
        model_requests=0)


def run(tag):
    target=PRIVATE/"live_preflight"/tag
    target.mkdir(parents=True,exist_ok=False)
    results={}
    errors={}
    for route in ("native","m6"):
        try:
            results[route]=check(route,target/route)
        except Exception as exc:
            import traceback
            (target/(route+".traceback")).write_text(traceback.format_exc(),encoding="utf8")
            errors[route]=type(exc).__name__
    if len(results)==2:
        a={row["name"]:row for row in results["native"]["tools"]}
        b={row["name"]:row for row in results["m6"]["tools"]}
        parity=set(b)==set(a)|{"m6_preview"} and all(b[name]==row for name,row in a.items())
    else:
        parity=False
    report=dict(cycle_id=CYCLE,status="pass" if parity and all(
        all(row["checks"].values()) for row in results.values()) else "failed",
        real_actual_fixture=True, errors=errors, parity=parity, results=results,
        model_requests=0, artifact=artifact(PRIVATE/"PREFLIGHT_DESIGN.json"))
    write(target/"PREFLIGHT.json",report)
    print(json.dumps(dict(status=report["status"], completed_fixture_arms=len(results),
        execution_errors=errors)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    run(parser.parse_args().tag)
