"""Owner process. The product returns an observation, this harness archives it."""
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import pin, save, need, verified


def deliver(root, method, install, name, pair_sha, registration_sha):
    where = root / name
    src = json.loads(verified(method).read_bytes())
    sys.path.insert(0,str(install.resolve()))
    from human_eye_plugin import registered_strip as api
    for item in src["product"]:
        path = install / "human_eye_plugin" / Path(item["path"]).name
        need(pin(path)["sha256"] == item["sha256"], "method_drift")
    need(Path(api.__file__).resolve().is_relative_to(install.resolve()), "wrong_runtime")
    registration = pin(where / "REGISTRATION.json")
    need(registration["sha256"] == registration_sha, "wrong_registration")
    request = json.loads(verified(src["contract"]).read_bytes())["request"]
    before = time.perf_counter()
    obs = api.observe_registered(
        registration, pair_sha256=pair_sha, request=request, deadline=before+15,
        intent=api.ReferenceIntent(pair_sha, "Registered surface", "same_index_from_owned_copy"))
    elapsed = time.perf_counter()-before
    need(obs["case"] == name and obs["request"] == request, "wrong_case")
    path = save(where / "OBSERVATION.json", obs)
    seal = save(where / "SEAL.json", dict(
        schema="m4.reference_strip.seal.v1", case=name, observation=path, **obs["evidence"],
        contract=src["contract"], method=method, read_only=True, geometry_edit_authorized=False,
        writes=0, observe_seconds=elapsed))
    print(json.dumps(dict(observation=path, seal=seal, elapsed=elapsed)))


if __name__ == "__main__":
    root, method, install, name, pair_sha, registration_sha = sys.argv[1:]
    deliver(Path(root), pin(method), Path(install), name, pair_sha, registration_sha)
