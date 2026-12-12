"""Replay A image delivery on disposable independent copies of each historical scene.

These calls exercise publication and ordinary argument shapes only. No remote
requests, live hosts, Blender writes or new model executions are started.
"""
from copy import deepcopy
import subprocess
from pathlib import Path
import re
import sys
import tempfile
import time
import traceback
from types import ModuleType, SimpleNamespace

sys.dont_write_bytecode = True
import history103 as h


def installed():
    """Use the archived, not the current, production serializer and publisher."""
    target = h.SLOTS[0].parents[2]/"product_B/PRODUCT.json"
    archive = h.read(target)
    assert archive["product"]["commit"] == h.A
    namespace = ModuleType("human_eye_plugin")
    namespace.__path__ = []
    sys.modules[namespace.__name__] = namespace
    modules = {}
    for leaf in ("shading_config", "appearance_config", "colour_surround", "originals", "appearance_response"):
        name = "local_refine_"+leaf
        relative = "human_eye_plugin/"+name+".py"
        git_object = h.A+":"+relative
        data = subprocess.check_output(["git","show",git_object],cwd=Path(__file__).parent)
        stamp = dict(git_object=git_object,sha256=h.digest(data),bytes=len(data))
        listed, = [x["sha256"] for x in archive["product"]["identity"]["source_files"] if x["path"]==relative]
        assert listed == stamp["sha256"]
        modules[relative] = stamp
        module = ModuleType("human_eye_plugin."+name)
        module.__package__ = "human_eye_plugin"
        sys.modules[module.__name__] = module
        setattr(namespace,name,module)
        exec(compile(data,git_object,"exec"),vars(module))
    lee = h.read(h.SLOTS[1].parents[2]/"product_B/PRODUCT.json")
    for name in ("local_refine_appearance_response.py","local_refine_originals.py"):
        rel = "human_eye_plugin/"+name
        listed, = [x["sha256"] for x in lee["product"]["identity"]["source_files"] if x["path"]==rel]
        assert listed == modules[rel]["sha256"]
    return namespace.local_refine_appearance_response,dict(product=h.A,manifest=h.pin(target),modules=modules,
                         matching_101_modules=["local_refine_appearance_response.py","local_refine_originals.py"])


def file_id(path):
    stat = path.stat()
    return f"{stat.st_dev:x}-{stat.st_ino:x}"


def space(folder):
    paths = [p for p in folder.rglob("*") if p.is_file()]
    unique = {file_id(p):p.stat().st_size for p in paths}
    return dict(file_names=len(paths), identities=len(unique), unique_file_payload=sum(unique.values()),
                logical_payload=sum(p.stat().st_size for p in paths))


def scratch_copy(src, destination):
    with destination.open("xb") as f:
        f.write(src.read_bytes())
    assert not src.samefile(destination) and destination.stat().st_nlink==1
    assert h.pin(destination)["sha256"]==h.pin(src)["sha256"]
    return destination


def stage(slot, summary, packets, directory):
    """Reconstitute input rows from the authenticated registered and actual clean render PNGs."""
    out = directory/"o"
    out.mkdir()
    visual = directory/"v"
    visual.mkdir()
    editor = SimpleNamespace(session_id=summary["binding"]["session"],visual_root=visual,
                             spec=dict(output_root=str(out),skin_appearance={"photos":{}}))
    table = {}
    inputs = h.read(slot/"ARMED_APP.json")["local_refine"]["skin_appearance"]["photos"]
    for item_no,stage in ((0,"gallery"),(1,"compare"),(3,"draft")):
        form,meta,packet,raw_text = packets[item_no]
        packet = deepcopy(packet)
        packet.pop("images")
        consent = packet["surround_reference"] if item_no==1 else packet
        declared = consent.pop("originals_delivery")["files"]
        if item_no==1:
            consent.pop("inline_image_bytes")
            consent.pop("linked_image_bytes")
        rows = []
        for receipt in declared:
            role = receipt["role"]
            name = "front" if role.startswith("front") else "oblique"
            source = summary["offered"][role]
            original_path = Path(source["registered"]["path"] if item_no==0 else source["path"])
            private = scratch_copy(original_path, visual/(role+".png"))
            camera = deepcopy(inputs[name]["camera"])
            if item_no==0:
                editor.spec["skin_appearance"]["photos"][role] = dict(file=h.pin(private),camera=camera)
            else:
                camera["crop"]=None
            rows.append(dict(h.pin(private),camera=camera,view=name,role=role,state=receipt["state"],
                             width=receipt["width"],height=receipt["height"]))
        packet["_surround_images" if item_no==1 else "_appearance_images"] = rows
        table[stage] = (form,packet,declared,packets[item_no][2])
    return editor,table


def publish(response, editor, folder, item, expected):
    form, value, targets, historical = item
    baseline = space(folder)
    call = form["op"]
    assert response.request(call,editor.session_id,editor.session_id) == call
    begin = time.perf_counter_ns()
    actual, imgs = response.image_content(editor,deepcopy(value),call)
    elapsed = time.perf_counter_ns()-begin
    assert actual["images"] == historical["images"] and list(map(h.block_image,imgs))==form["images"]
    files = actual.get("surround_reference",actual)["originals_delivery"]["files"]
    new = space(folder)
    content = h.json.dumps(actual,ensure_ascii=False)
    packet = {"content":[{"type":"text","text":content},*imgs]}
    response.record_published(editor,call,packet)
    if call["op"]=="view_preview":
        stamp,recorded = editor._appearance_published
        assert stamp==[actual["preview_ref"],actual["preview_render_state_sha256"]] and files==recorded
        response.verify_decision_files(response._output(editor),recorded)
    pins = []
    expected_files = deepcopy(historical)
    for historical_file,fresh in zip(targets,files,strict=True):
        role = fresh["role"]
        path = h.checked(fresh)
        source = folder/"v"/(role+".png")
        assert source.samefile(path) and source.stat().st_nlink>=2 and fresh["publication"]==expected
        assert all(fresh[k]==historical_file[k] for k in ("role","state","bytes","width","height","sha256"))
        assert path.parts[-2:]==Path(historical_file["path"]).parts[-2:]
        pins.append(dict(role=role,bytes=fresh["bytes"],sha256=fresh["sha256"],alias=True,
                         public=str(path.relative_to(folder)),file_id=file_id(path),publication=fresh["publication"]))
    expected_files.get("surround_reference",expected_files)["originals_delivery"]["files"] = files
    assert actual==expected_files
    return dict(call_ns=elapsed,images=pins,model_image_payload_bytes=form["image_bytes"],
                unsigned_text_utf8=len(content.encode("utf8")),root_before=baseline,root_after=new,
                incremental_payload_bytes=new["unique_file_payload"]-baseline["unique_file_payload"],
                incremental_names=new["file_names"]-baseline["file_names"])


def try_overwrite(scratch, paths, expected, substitute, history):
    aliases = [Path(x) for x in paths]
    assert all(p.resolve(strict=True).is_relative_to(scratch) and not p.is_symlink() for p in aliases)
    assert len({file_id(p) for p in aliases})==1
    assert aliases[0].stat().st_nlink==len(aliases)
    assert all(not p.samefile(old) for p in aliases for old in history)
    before = [h.pin(p)["sha256"] for p in aliases]
    assert set(before)=={expected}
    sample = substitute.read_bytes()
    assert h.digest(sample)!=expected
    with aliases[0].open("wb") as file:
        file.write(sample)
    after = [h.pin(p)["sha256"] for p in aliases]
    assert set(after)=={h.digest(sample)}
    return dict(paths=[str(p.relative_to(scratch)) for p in aliases],file_id=file_id(aliases[0]),
                before=before,after=after,substitute_bytes=len(sample),overwrote_once=True)


def exercise(response, slot, summary, packets, target):
    before = {}
    for picture in summary["offered"].values():
        source = Path((picture.get("registered") or picture["internal_full"])["path"])
        for name in (source,Path(picture["path"])):
            before[name] = h.pin(name)
    with tempfile.TemporaryDirectory(prefix="once-",dir=target) as scratch:
        folder = Path(scratch).resolve(strict=True)
        assert folder.parent == target and not folder.is_symlink()
        editor,stages = stage(slot,summary,packets,folder)
        for form,*_ in packets:
            assert response.request(form["op"],editor.session_id,editor.session_id) == form["op"]
        starts = space(folder)
        first = {k:publish(response,editor,folder,item,"written") for k,item in stages.items()}
        repeat = {k:publish(response,editor,folder,item,"reused") for k,item in stages.items()}
        no_changes = space(folder)
        assert no_changes["file_names"]-starts["file_names"]==12
        assert no_changes["unique_file_payload"]==starts["unique_file_payload"]
        assert no_changes["logical_payload"]==2*starts["logical_payload"]
        # Separate output root with its own registration of the same file. No old source path is published.
        sibling = deepcopy(editor)
        sibling.spec['output_root']=str(folder/"sibling")
        (folder/"sibling").mkdir()
        twin = publish(response,sibling,folder,stages["gallery"],"written")
        front = folder/first["gallery"]["images"][0]["public"]
        other = folder/twin["images"][0]["public"]
        actual = folder/first["draft"]["images"][-1]["public"]
        crossed = try_overwrite(folder,[front,folder/"v/front.png",other],
                                summary["offered"]["front"]["sha256"],folder/"v/front_preview.png",before)
        evidence = try_overwrite(folder,[actual,folder/"v/target_angle_preview.png"],
                                 summary["offered"]["target_angle_preview"]["sha256"],
                                 folder/"v/target_angle_before.png",before)
        faults = {}
        try:
            response.verify_decision_files(response._output(editor),editor._appearance_published[1])
        except ValueError as error:
            faults["review_after_external_write"] = str(error)
        try:
            response.image_content(editor,deepcopy(stages["gallery"][1]),stages["gallery"][0]["op"])
        except ValueError as error:
            faults["gallery_after_external_write"] = str(error)
        assert len(faults)==2 and h.pin(front)["sha256"]==crossed["after"][0]
        ending = space(folder)
    assert not folder.exists() and all(h.pin(path)==expected for path,expected in before.items())
    return dict(first=first,repeated=repeat,second_gallery=twin,
                public_changed_source_and_second_publication=crossed,
                decision_changed_internal_clean=evidence,after_changes=faults,
                removed=ending,temporary_directory_absent=True,immutable_files_rechecked=len(before))


def seal(name):
    if not re.fullmatch(r"history_[0-9]{3}",name):
        raise ValueError("expected new history_NNN directory")
    h.RAW.mkdir(parents=True,exist_ok=True)
    target = h.RAW/name
    target.mkdir()
    assert target.resolve()==target and not target.is_symlink()
    start = time.perf_counter_ns()
    try:
        response,source = installed()
        h.dump(target/'CODE.json',dict(source=source,scripts=[h.pin(h.__file__),h.pin(__file__)]))
        items = []
        for slot in h.SLOTS:
            summary,packets = h.run(slot)
            h.dump(target/(slot.name+".json"),summary)
            begin = time.perf_counter_ns()
            result = exercise(response,slot,summary,packets,target)
            result["elapsed_ns"] = time.perf_counter_ns()-begin
            h.dump(target/(slot.name+"_SCRATCH.json"),result)
            packet = summary["latest_six"][1]
            row = {k:summary[k] for k in ("slot","historical_product","binding","comparison","gallery_aliases",
                    "missing","required_links_open","request_bytes","response_bytes","scene_images",
                    "scene_image_bytes","published_png_logical_bytes","history_read_ns")}
            row.update(stitched_wait_frames=sum(len(item["received"]["frames"])-1 for item in summary["latest_six"]),
                       comparison_received=packet['text_delivery'],scratch_discard=result["removed"],
                       raw_receipt=h.pin(target/(slot.name+".json")),simulation_receipt=h.pin(target/(slot.name+"_SCRATCH.json")))
            items.append(row)
            print(slot.name,summary["missing"],result["removed"],flush=True)
        first,second = [obj["binding"] for obj in items[1:]]
        assert all(first[k]==second[k] for k in ("gallery","render","current","reference"))
        assert all(first[k]!=second[k] for k in ("session","comparison","draft","review","operation"))
        h.dump(target/"SUMMARY.json",dict(cases=items,actual_new_business=0,new_model_calls=0,elapsed_ns=time.perf_counter_ns()-start,
            lee_identical_image_bindings_and_distinct_sessions=True,scope="archived responses plus isolated A publication, no new rendering"))
    except Exception:
        h.dump(target/"FAILED.json",dict(traceback=traceback.format_exc(),elapsed_ns=time.perf_counter_ns()-start))
        raise


if __name__=="__main__":
    seal(sys.argv[1])
