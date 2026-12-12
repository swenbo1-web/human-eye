"""Use the original Blender GUI and stdio with only the registered source changed."""
from argparse import ArgumentParser
from functools import partial
from stock102 import ROOT, PUBLIC, BOX, legacy, host, colour, old, read, pin, put, ensure, full_frame

ENG = ROOT / "engineering"
CONTROLS = ROOT / "source/controls_001/PUBLIC.json"
AUX = ENG / "inputs/PUBLIC.json"


def monitored(driver, case, folder, owner, client, lane, result):
    with old.Window(owner.pid, client.process.pid) as monitor:
        try:
            driver(case, folder, owner, client, lane, result)
        finally:
            pass
    result["all_memory"] = put(folder / "WINDOW_MEMORY.json", monitor.readback())


def run(generation, action, branch, commit, product):
    cases = read(PUBLIC)["cases"]
    case = branch
    if branch in {"shared", "wrong_uv", "foreground"}:
        cases.update(read(CONTROLS)["cases"])
    if branch == "lee":
        cases = read(AUX)["lee"]
        case = "texture"
    if branch in {"oversized", "missing"}:
        case = "texture"
    src = full_frame(cases[case])
    lane = host.lee_lane(src)
    reference = None if branch == "missing" else colour.visible_reference(cases["healthy"], "same-side-source")
    if branch == "oversized":
        reference["texture"] = colour.source_pin(pin(ENG/"inputs/invalid-width.png"))
    config = colour.arm(lane, src, reference)
    package = old.old.export(commit, ROOT / product / "PRODUCT.json")
    host.ROOT = ROOT
    box = read(AUX)["lee_box"] if branch == "lee" else BOX
    if action in {"strict", "ticket", "protection"}:
        driver = partial(legacy.decision, box=box, action=action)
    elif action == "legacy":
        driver = partial(old.old.candidate, box=box, mode="revert")
    else:
        driver = partial(old.propose, box=box, action=action)
    return host.run(generation, case, package, lane, partial(monitored, driver),
                    candidate=config, product_commit=commit)


if __name__ == '__main__':
    cli = ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('action', choices=['save', 'revert', 'guard', 'legacy', 'strict', 'ticket',
                                        'protection', 'read', 'camera', 'stale'])
    cli.add_argument('--branch', default='texture')
    cli.add_argument('--commit', required=True)
    cli.add_argument('--product', default='product_B')
    opts = cli.parse_args()
    result = run(**vars(opts))
    if result["status"] == "driver_failure":
        print(result["exception"][-800:])
        raise SystemExit(1)
