"""Independently transfer the exact geometry qualification across a presentation-only revision."""
from argparse import ArgumentParser
import ast
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from audit095 import RAW, linked, photos, pin, read


NATIVE = "human_eye_plugin/posed_garment_contact_native.py"
SERVICE = "human_eye_plugin/posed_garment_contact_service.py"
EARLIER = "0c59a0c38"
FINAL = "9782fa79d5a3cd7dc0db444c02661bbc0e1d6caa"


def git(*args):
    return subprocess.check_output(["git", *args])


class ReportOrder(ast.NodeTransformer):
    def visit_Module(self, node):
        node.body = [row for row in node.body if getattr(row, "name", "") != "_findings"]
        return self.generic_visit(node)

    def visit_Dict(self, node):
        if not any(isinstance(key, ast.Constant) and key.value == "samples" for key in node.keys):
            return self.generic_visit(node)
        if not any(isinstance(key, ast.Constant) and key.value == "scene_restoration" for key in node.keys):
            return self.generic_visit(node)
        retained = [(key, value) for key, value in zip(node.keys, node.values, strict=True)
                    if not isinstance(key, ast.Constant) or key.value != "sample_findings"]
        retained.sort(key=lambda row: ast.dump(row[0]))
        node.keys, node.values = (list(col) for col in zip(*retained))
        return self.generic_visit(node)


def _native(data):
    return ast.dump(ReportOrder().visit(ast.parse(data)), include_attributes=False)


def _service(data, presentation):
    tree = ast.parse(data)
    if presentation:
        payload, = [fn for fn in tree.body if getattr(fn, "name", "") == "image_content"]
        assignment = payload.body.pop(-2)
        assert ast.unparse(assignment) == "full_samples = response.pop('samples')"
        result = payload.body[-1].value.elts[0]
        assert result.keys[-1].value == "samples" and ast.unparse(result.values[-1]) == "full_samples"
        result.keys.pop()
        result.values.pop()
    return ast.dump(tree, include_attributes=False)


def transfer(output):
    earlier = git("rev-parse", EARLIER).decode().strip()
    changed = git("diff", "--name-only", earlier, FINAL).decode().splitlines()
    assert set(changed) == {NATIVE, SERVICE}
    old_native, new_native = (git("show", f"{head}:{NATIVE}") for head in (earlier, FINAL))
    old_service, new_service = (git("show", f"{head}:{SERVICE}") for head in (earlier, FINAL))
    assert _native(old_native) == _native(new_native)
    assert _service(old_service, False) == _service(new_service, True)
    prior = RAW / "fixture/INDEPENDENT_B_midpose.json"
    proof = read(prior)
    assert proof["natural_eligible"] and proof["case"] == "midpose"
    assert read(linked(proof["product"]))["product"]["commit"] == earlier
    actual = RAW / "product_B_presentation/PRODUCT.json"
    assert read(actual)["product"]["commit"] == FINAL
    data = {"natural_eligible": True, "case": "midpose", "native_receipt": proof["native_receipt"],
            "basis_independent": pin(prior), "product": pin(actual), "geometry_qualified_commit": earlier,
            "ordinary_presentation_commit": FINAL, "requires_final_actual_App": True,
            "changes": [
                {"file": name, "earlier_sha256": sha256(old).hexdigest(), "final_sha256": sha256(new).hexdigest()}
                for name, old, new in ((NATIVE, old_native, new_native), (SERVICE, old_service, new_service))
            ]}
    return data


def same_fields(rows):
    return [{key: value for key, value in row.items() if key != "elapsed_ns"} for row in rows]


def shown_early(text, key, value):
    start = text.index('"' + key + '"')
    payload = text.index(":", start + len(key) + 2) + 1
    while text[payload].isspace():
        payload += 1
    decoded, end = json.JSONDecoder().raw_decode(text, payload)
    assert decoded == value and end < 20_000, (key, end)
    return [start, end]


def app_transfer(result_path):
    app = read(result_path)
    transfer_path = RAW / "fixture/INDEPENDENT_PRESENTATION_BASIS.json"
    basis = read(transfer_path)
    assert app["status"] == "client_preflight_pass" and app["count_actual_turns"] == 0
    assert app["candidate"] == basis["product"] and app["native_before"] == app["native_after"]
    assert not app.get("submission_audit_failed")
    replays = app["preflight"]["ordinary_readonly_replays"]
    assert len(replays) == 2
    audited = []
    for row in replays:
        compared = read(linked(row["native_receipt"]))
        stock = read(linked(row["app_receipt"]))
        packet = stock["reply"]
        text = packet["content"][0]["text"]
        value = json.loads(text)
        assert value == stock["body"] and not packet.get("isError")
        assert value["read_only"] and value["writes"] == 0 and value["scene_restoration"]["exact_state_verified"]
        assert value["coverage"] == compared["value"]["coverage"] and not value["coverage"]["continuous_check"]
        assert value["limitations"] == compared["value"]["limitations"]
        assert all(value["limitations"][key] == "unknown" for key in
                   ("cloth_thickness", "solid_penetration_depth", "repair_amount", "exact_first_contact_time"))
        assert same_fields(value["samples"]) == same_fields(compared["value"]["samples"])
        heads = value["sample_findings"]
        assert [(p["frame"], p["crossing_pairs"]) for p in heads] == [(49., 0), (49.5, 7), (50., 0)]
        for short, full in zip(heads, value["samples"], strict=True):
            triples = [[w["sleeve"]["triangle"], w["arm"]["triangle"], w["relation"]] for w in full["witnesses"]]
            assert short["native_pairs"] == triples
            if triples:
                example = short["example"]
                assert all(example[role]["point_world_m"] == full["witnesses"][0][role]["point_world_m"]
                           for role in ("sleeve", "arm"))
        images = []
        for content in packet["content"][1:]:
            raw = b64decode(content["data"], validate=True)
            images.append({"sha256": sha256(raw).hexdigest(), "bytes": len(raw)})
        assert [p["sha256"] for p in images] == [p["sha256"] for p in compared["images"]]
        durable = photos({"value": value, "images": images})
        assert len(durable) == 6
        positions = {key: shown_early(text, key, value[key]) for key in
                     ("coverage", "limitations", "sample_findings", "originals_delivery")}
        audited.append({"app_receipt": row["app_receipt"], "prior_ordinary_receipt": row["native_receipt"],
                        "full_samples_exact_except_wall_clock": True, "earliest_required_field_spans": positions,
                        "raw_text_characters": len(text), "durable_png_verified_after_exit": durable})
    return {"natural_eligible": True, "case": "midpose", "native_receipt": basis["native_receipt"],
            "product": basis["product"], "basis_independent": pin(transfer_path), "app_preflight": pin(result_path),
            "independently_recomputed_actual_final_app": audited}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--app", type=Path)
    args = cli.parse_args()
    path = args.out.resolve()
    assert path.parent == RAW / "fixture"
    data = app_transfer(args.app.resolve(strict=True)) if args.app else transfer(path)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(pin(path))
