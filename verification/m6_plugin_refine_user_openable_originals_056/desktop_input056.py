"""Extract exact delivered links for installed-client parser replay."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re
from urllib.parse import unquote


LINK = re.compile(r"\[[^\]\r\n]+\]\((?:<[^>\r\n]+>|[^()\r\n]+)\)")


def pin(path):
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path.resolve()), "bytes": path.stat().st_size, "sha256": digest}


def _destination(markdown):
    return unquote(markdown.partition("](")[2][:-1].strip().removeprefix("<").removesuffix(">"))


def build(direct_path, answer_path=None):
    call = json.loads(direct_path.read_bytes())
    result = call.get("reply", call.get("result"))
    body = json.loads(next(row["text"] for row in result["content"] if row["type"] == "text"))
    files = body["originals_delivery"]["files"]
    assert len(files) == 2 and {r["role"] for r in files} == {"target_angle_preview", "portrait_preview"}
    answer = answer_path.read_text(encoding="utf-8") if answer_path else None
    entries = {}
    for file in files:
        path = Path(file["path"])
        record = pin(path)
        assert record["bytes"] == file["bytes"] and record["sha256"] == file["sha256"]
        markdown = file["markdown_link"]
        if answer is not None:
            matches = [m.group() for m in LINK.finditer(answer) if Path(_destination(m.group())) == path]
            if not matches:
                raise ValueError(f"The real final reply has no link for {file['role']}")
            markdown = matches[0]
        entries[file["role"]] = {"source_artifact": record, "markdown_link": markdown}
    return {"slots": [{"slot": "s06", "preserved_private_originals": entries}],
            "actual_receipt": pin(direct_path), "actual_final": pin(answer_path) if answer_path else None}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--call", type=Path, required=True)
    cli.add_argument("--final", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    record = build(args.call, args.final)
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(record, out, ensure_ascii=False, indent=2)
        out.write("\n")
