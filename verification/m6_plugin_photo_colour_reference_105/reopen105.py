"""Decode all full-size local files linked by the engineering gallery and verify identities."""
from html.parser import HTMLParser
import json
from hashlib import sha256
from pathlib import Path
from PIL import Image

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
SITE = ROOT / "intake"


class Targets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "img"):
            href = dict(attrs)["href" if tag == "a" else "src"]
            path = (SITE/href).resolve(strict=True)
            assert path.is_relative_to(ROOT) and path.is_file()
            (self.links if tag == "a" else self.images).append(path)


def verify():
    items = json.loads((SITE/"OPENABLE.json").read_bytes())
    page = Path(items["page"]["path"])
    assert sha256(page.read_bytes()).hexdigest() == items["page"]["sha256"]
    parser = Targets()
    parser.feed(page.read_text(encoding="utf-8"))
    parser.close()
    assert parser.images == parser.links[1:] and len(set(parser.images)) == 6
    assert len(parser.links)==7 and parser.links[0].suffix == ".blend"
    for record, file in zip(items["cases"][0]["retained"], parser.links, strict=True):
        assert Path(record["path"])==file and file.stat().st_size == record["bytes"]
        assert sha256(file.read_bytes()).hexdigest() == record["sha256"]
        if file.suffix==".png":
            with Image.open(file) as im:
                im.load()
                assert im.size == (1440,1440)
    print("Page, 6 local PNG links, 1 editable file hash verified.")


if __name__ == "__main__":
    verify()
