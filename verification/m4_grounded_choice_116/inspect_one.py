"""Single-use assistant handoff over the existing 113/115 private Blender runner."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_assisted_inspection_115"))
from run_one import execute, need, put, pin, checked

INTENT = ("只看正面原图，在允许的位置中选一条水平短线，尽量让中点穿过你最想复查的局部凹凸。"
          "给出的百分比相对整幅照片。留意原本的雕塑、纹路和轮廓。"
          "没有明确的局部目标，或没有可用位置时，选择 skip。无需判断损伤或修复。")
FORMATS = ("openai_responses", "openai_chat", "anthropic", "gemini", "mcp")


def read_question(q, adapter):
    """Decode the actual serialized adapter output. No access to private provider APIs."""
    messages, schema = json.loads(compact([q.messages, q.output_schema]))
    need(len(messages)==1 and messages[0]["role"]=="user", "message_count")
    message = messages[0]
    prompt, image = message["parts" if adapter=="gemini" else "content"]
    if adapter == "openai_responses":
        encoded = image["image_url"].split(",", 1)[1]
    elif adapter == "openai_chat":
        encoded = image["image_url"]["url"].split(",", 1)[1]
    elif adapter == "anthropic":
        encoded = image["source"]["data"]
    elif adapter == "gemini":
        encoded = image["inline_data"]["data"]
    else:
        encoded = image["data"]
    return dict(text=prompt["text"], schema=schema), base64.b64decode(encoded, validate=True)


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode("utf8")


def read_once(*, include_numbers, **args):
    from human_eye_plugin.reference_brief import review_brief
    root = args["workspace"]
    need(include_numbers is True and args["paired"] is None, "scope")
    snapshot = review_brief(**args)
    return save_pages(root, snapshot)


def save_pages(root, snapshot):
    region = root/"REGION.json"
    original = pin(region)
    value = json.loads(checked(original))
    sm = snapshot.summary()
    pages = {k:snapshot.detail(k) for k in ("stations","reference","limits")}
    nums = value["numbers"]
    need(sm["status"] == nums["status"] and sm["calls"] == value["calls"] and
         pages["stations"]["current"] == nums["current"] and
         sm["reference"] is sm["estimate"] is None and
         all(x["writes"] == 0 and x["read_only"] is True and x["health"] == "unknown"
             and x["geometry_edit_authorized"] is x["trial_authorized"] is False
             for x in [sm,*pages.values()]), "wrong_pages")
    test = snapshot.summary()
    test["primary"] = {"index":-1}
    test = snapshot.detail("stations")
    test["current"] = {"stations":[]}
    need(sm == snapshot.summary() and pages["stations"] == snapshot.detail("stations")
         and pin(region) == original, "mutable_reply")
    put(root/"BRIEF.json", dict(summary=sm, pages=pages))
    return value


def exchange(folder, arm, index, locked):
    """Project the one declared intent onto the nine old centres when requested."""
    def choose(menu, original):
        from human_eye_plugin.photo_choice import photo_choice
        import joint
        folder.mkdir()
        adapter = FORMATS[index%5]
        structured = index%2 == 0
        def ask(q):
            page, raw = read_question(q, adapter)
            need(raw == original and sha256(raw).hexdigest()==menu["image_sha256"], "wrong_adapter_image")
            need(menu["menu_id"] not in str(page) and "world_m" not in str(page), "leaked_context")
            # Keep the receipt of the original photo rather than another image file.
            put(folder/"WIRE.json", dict(format=adapter, structured=structured,
                original=menu["image_sha256"], request_sha=sha256(compact(q.messages)).hexdigest(),
                prompt_bytes=len(compact(page)), transfer_bytes=len(compact(q.messages))))
            prompt = folder/"OFFER.json"
            answer = folder/"ANSWER.json"
            receipt = folder/"OFFER.tmp"
            if arm == "agent":
                need(not answer.exists(), "premature_answer")
                put(receipt, page)
                start = time.perf_counter_ns()
                receipt.rename(prompt)
                stop = time.monotonic() + 52
                while not answer.is_file():
                    need(time.monotonic() < stop, "no_decision")
                    time.sleep(.05)
                elapsed = time.perf_counter_ns()-start
                need(not answer.is_symlink() and answer.resolve()==answer and
                     0<answer.stat().st_size<=256, "answer_shape")
                choice = joint._decode(answer.read_bytes()) if structured else json.loads(answer.read_bytes())
            else:
                put(prompt, page)
                elapsed = 0
                if arm == "matched":
                    prior = json.loads(checked(locked))["choice"]
                    if prior == "skip":
                        label = "skip"
                    else:
                        need(prior in {r+c for r in "ABCDE" for c in "12345"}, "bad_original_label")
                        i = min(3, max(1, ord(prior[0])-65))-1
                        j = min(3, max(1, int(prior[1])-1))-1
                        label = menu["rows"][i][j]
                else:
                    label = {"smoke":"C3","edge":"A5","decline":"skip"}[arm]
                choice = {"choice":label} if structured else label
                put(answer, choice)
            put(folder/"COST.json",dict(wait_ns=elapsed, answer_bytes=len(compact(choice))))
            return q.answer(choice)
        callback = photo_choice(ask, intent=INTENT, format=adapter, structured=structured)
        picked = callback(menu, original)
        put(folder/"HOST.json", picked)
        return picked
    return choose


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_python_-IB")
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("bundle", type=Path)
    ap.add_argument("cases", type=Path)
    ap.add_argument("sha")
    ap.add_argument("name")
    ap.add_argument("mode", choices=["agent","matched","smoke","edge","decline"])
    ap.add_argument("destination", type=Path)
    ap.add_argument("--pinned", type=Path)
    ap.add_argument("--digest")
    a = ap.parse_args()
    a.numbers = True
    index = 0 if a.name=="smoke" else int(a.name[1:])-1
    lock = None
    if a.mode=="matched":
        key = pin(a.pinned)
        need(a.digest == key["sha256"], "unsealed_control")
        lock = json.loads(checked(key))["answers"][a.name]
    choose = exchange(a.destination.resolve()/"interaction", a.mode, index, lock)
    execute(a, chooser=choose, assisted_policy=("assisted_horizontal" if lock else "assisted_grid"),
            read_region=read_once)


if __name__ == "__main__":
    main()
