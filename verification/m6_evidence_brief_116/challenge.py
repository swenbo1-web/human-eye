"""Consumer-only fault injection. Read only 116 REGION records. No scene or RPC."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
from check_pages import check, read, fingerprint
from human_eye_plugin import reference_brief


def run(root):
    scores = read(HERE/"CHECKED.json")
    recorded = []
    for group, batch in (("original", "live_001"), ("joint", "live_joint_001")):
        for name, stats in scores[group].items():
            if "pages_digest" not in stats:
                continue
            folder = root/batch/"slots"/name
            reply = read(folder/"workspace"/"REGION.json")
            check(fingerprint(reply["numbers"]) == stats["numbers_digest"], "wrong_example")
            recorded.append((folder, reply, stats["pages_digest"]))
    totals = dict(same=0, rejected=0, same_public_pages_different_receipt=0)
    for dest, _, expected in recorded:
        for source, reply, signature in recorded:
            # Simulate a dispatcher returning the wrong prior owner's public response.
            # The canonical saved records are kept in place and never edited.
            with patch.object(reference_brief, "review_region", return_value=reply) as boundary:
                try:
                    v = reference_brief.review_brief(owner_session=None, binding_pin=None,
                          workspace=dest/"workspace", host_port=None, region_xyxy_px=None)
                except ValueError as error:
                    check(source != dest and str(error) == "different_owner_report", "unexpected_rejection")
                    totals["rejected"] += 1
                    totals["same_public_pages_different_receipt"] += int(expected == signature)
                else:
                    pages = dict(summary=v.summary(), **{k: v.detail(k) for k in v.summary()["detail"]})
                    check(dest == source and fingerprint(pages) == expected, "receipt_substitution")
                    totals["same"] += 1
                check(boundary.call_count == 1, "extra_request")
    count = len(recorded)
    check(count == totals["same"] == 25 and totals["rejected"] == count*(count-1), "count")
    print(json.dumps(totals))


if __name__ == "__main__":
    check(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2, "python -IB challenge.py ROOT")
    run(Path(sys.argv[1]).resolve(strict=True))
