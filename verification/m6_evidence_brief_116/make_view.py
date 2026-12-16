"""Make an offline 116 reader, optionally with this run's original development photographs."""
import base64
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_pages import HERE, confirm, read


def build(output, *, batches=None):
    cases, facts = read(HERE/"EXAMPLES.json"), read(HERE/"CHECKED.json")
    confirm(facts, cases)
    images, choice = {}, {}
    if batches is not None:
        from hashlib import sha256
        for case in cases:
            batch = "live_joint_001" if case == "offset" else "live_001"
            score = (facts["joint"] if case == "offset" else facts["original"])[case]
            slot = batches/batch/"slots"/case
            if sha256((slot/"PAGES.json").read_bytes()).hexdigest() != score["pages_file_sha256"]:
                raise ValueError("different_review")
            folder = slot/"workspace"/"m4_actual"
            data = (folder/"OBSERVATION.json").read_bytes()
            if sha256(data).hexdigest() != read(folder/"OWNER_STDOUT.json")["observation"]["sha256"]:
                raise ValueError("changed_observation")
            src = json.loads(data)["current"]
            if src != read(slot/"registration"/"CURRENT.json")["current"]:
                raise ValueError("different_registration")
            ids = []
            for name in ("front", "oblique"):
                f = src["views"][name]["file"]
                path = Path(f["path"]).resolve(strict=True)
                sources = (batches/"sources_001").resolve(strict=True)
                if not path.is_relative_to(sources) or path.name != name+".png":
                    raise ValueError("unexpected_image_location")
                data = path.read_bytes()
                key = sha256(data).hexdigest()
                if (key != f["sha256"] or len(data) != f["bytes"]
                        or data != (slot/"workspace"/(name+".png")).read_bytes()):
                    raise ValueError("changed_png")
                ids.append(key)
                images[key] = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
            choice[case] = ids
    # Match compact Python wire accounting, including the .0 of integral floats.
    sizes = {name: (facts["joint"] if name == "offset" else facts["original"])[name]["bytes"]
             for name in cases}
    text = json.dumps(dict(cases=cases, images=images, photos=choice, sizes=sizes),
                      ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE/"viewer.html").read_text(encoding="utf8")
    with output.open("xb") as handle:
        handle.write(template.replace("/* RECORDS */null", text).encode("utf8"))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("python -IB make_view.py NEW_HTML [PRIVATE_116_ROOT]")
    build(Path(sys.argv[1]), batches=Path(sys.argv[2]) if len(sys.argv)==3 else None)
