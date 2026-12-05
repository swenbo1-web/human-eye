"""Qualify the actual M4→M6 point chain and edit on one owned Blender scene."""
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns

import numpy as np

from check082 import (address, ensure, frozen_points, host, invoke, load_originals, prepare_trial, preview_finish,
                      projected, put, read, request, verify_point)
from candidate081 import fail


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import m4_runtime as m4


class M4Client(host.base.Client):
    """Use the ordinary JSON-RPC client's wire and close logic for the sealed M4 start command."""
    def __init__(self, folder, argv):
        self.folder = folder
        folder.mkdir()
        self.error = (folder / "STDERR.txt").open("xb")
        self.tx = (folder / "TX.jsonl").open("xb")
        self.rx = (folder / "RX.jsonl").open("xb")
        self.sequence = 0
        self.queue = Queue()
        self.process = subprocess.Popen(argv, cwd=folder, creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.error)
        put(folder / "SPAWN.json", {"argv": argv, "cwd": str(folder), "pid": self.process.pid, "start_ns": perf_counter_ns()})
        self.thread = Thread(target=self.receive, daemon=True)
        self.thread.start()


@contextmanager
def m4_client(leaf, owner):
    config = m4.config(leaf / "m4_config", owner.port)
    rpc = M4Client(leaf / "m4_stdio", config)
    try:
        hello = rpc.initialize()
        ensure(hello["_meta"]["human_eye"]["source_sha256"] == m4.SOURCE, hello)
        put(leaf / "M4_IDENTITY.json", hello)
        listing = rpc.rpc("tools/list", {})["tools"]
        ensure(any(row["name"] == m4.TOOL for row in listing), listing)
        put(leaf / "M4_TOOLS.json", listing)
        yield rpc
    finally:
        rpc.close()


@contextmanager
def optics(owner, leaf, view, phase):
    host.base.gui_qa(owner, phase + "_ENTER", m4.change_optics(view, True), leaf)
    try:
        yield
    finally:
        host.base.gui_qa(owner, phase + "_EXIT", m4.change_optics(view, False), leaf)


def m4_frame(rpc, leaf, label, args, current, *, front=True):
    frame = invoke(rpc, leaf, label, args, tool=m4.TOOL)
    cards = [row for row in frame["registered_frame_pick"] if row["frame"]["image_ref"].startswith("native-appearance-image:")]
    ensure(len(cards) == 1, cards)
    card = cards[0]
    part = read(leaf / (label + ".json"))["images"]
    ensure(len(part) == 1 and part[0]["sha256"] == card["frame"]["image_sha256"] and
           card["native_content_block_index"] == part[0]["content_index"], part)
    camera = frame["facts"]["native_appearance"]["camera"]
    ensure(frame["facts"]["native_appearance"]["render_restored"] and camera["size_px"] == [card["width"], card["height"]], frame)
    if front:
        alignment = m4.front_alignment(frame, current)
        ensure(alignment is not None, camera)
    else:
        alignment = None
    return {"token": card["frame"], "camera": camera, "alignment": alignment, "width": card["width"],
            "height": card["height"], "body": frame, "image": part[0]}


def pick_request(pixel, frame, *, intent=None):
    selection = {"mode": "registered_frame_pick", "frame": frame, "pixel": pixel}
    if intent is not None:
        selection["view_intent"] = intent
    return {"include_image": intent is not None, "response_detail": "full", "query": selection}


def native_pick(rpc, leaf, label, pixel, frame):
    value = invoke(rpc, leaf, label, pick_request(pixel, frame), tool=m4.TOOL)
    ensure(value["status"] == "observed" and value["pixel"] == pixel and value["frame"] == frame and
           value["read_only"] is True and value["execution_authority"] is False, value)
    return value


def packed_seed(value, sources):
    hit = value["hit"]
    frozen = sources["current"]
    ensure(hit["object_name"] == frozen["object_name"] and value["binding"]["runtime_source_sha256"] == m4.SOURCE, value)
    face = hit["source_triangle_index"]
    actual = np.asarray(hit["point_world_m"], dtype=float)
    with np.load(frozen["native"]["path"], allow_pickle=False) as scene:
        ids = scene["triangles"][face]
        a, b, c = scene["world"][ids]
        uv = np.linalg.lstsq(np.stack((b-a, c-a), axis=1), actual-a, rcond=None)[0]
        bary = np.array([1-uv.sum(), *uv])
        ensure((bary >= 0.).all() and np.linalg.norm(bary @ scene["world"][ids] - actual)*1000 < .008, value)
        return {"face": face, "ordered_vertices": ids.tolist(), "world_m": actual.tolist(),
                "barycentric": bary.tolist()}


def verify_projection(observed, addresses, camera, sources):
    hit = observed["hit"]
    optics = camera["camera"]
    w, h = optics["size_px"]
    homog = np.array([*hit["point_world_m"], 1.])
    clip = np.asarray(optics["projection_matrix"]) @ np.asarray(optics["view_matrix"]) @ homog
    expected = np.array([(0.5+clip[0]/clip[3]/2)*w, (0.5-clip[1]/clip[3]/2)*h])
    pixel = observed["pixel"]
    own = np.array([pixel["column"]+.5, pixel["row"]+.5])
    ensure(float(np.max(np.abs(expected-own))) < .03, observed)
    forward = m4.native_current_point(observed, sources["current"])
    ensure(forward is not None and forward["image_ref"] == addresses["current"]["image_ref"] and
           float(np.max(np.abs(np.array(forward["pixel"])-addresses["current"]["pixel"]))) < .001, forward)
    return {"independent_m4_native_projection_px": expected.tolist(), "runtime_m6_current_address": forward,
            "independent_m6_current_address": addresses["current"]}


def front_pick(frame, view, seed, *, row_offset=0, column_offset=0):
    x, y = projected(view, seed["world_m"])
    sw, sh = view["full_resolution"]
    w, h = frame["width"], frame["height"]
    return {"column": int(x*w/sw)+column_offset,"row": int(y*h/sh)+row_offset,"width": w,"height": h}


def mutation_controls(m4_rpc, rpc, owner, leaf, session, primary, sources):
    target_args = request(session, primary["address"])
    result = {}
    frame_number, subframe = sources["current"]["frame"]
    subject = sources["current"]["object_name"]
    view = sources["current"]["views"]["front"]
    subject_code = f"o=bpy.context.scene.objects[{subject!r}]\n"
    edits = (
        ("ACTUAL_FRAME",f"bpy.context.scene.frame_set({frame_number+1})",
         f"bpy.context.scene.frame_set({frame_number}, subframe={subframe})", "guided_reference_current_source_changed"),
        ("ACTUAL_EXTERNAL_EDIT",subject_code + "bpy.app.driver_namespace['he082_origin']=tuple(o.location)\no.location.x += .00021",
         subject_code + "o.location=bpy.app.driver_namespace.pop('he082_origin')", "guided_reference_original_image_expired_after_geometry_change"),
    )
    for label, change, undo, marker in edits:
        frame = m4_frame(m4_rpc, leaf, "M4_FRESH_BEFORE_"+label, {"include_image":True,"response_detail":"full",
                         "query":{"mode":"native_appearance"}}, sources["current"])
        pick = front_pick(frame, view, primary["point"])
        valid = native_pick(m4_rpc, leaf, "M4_VALID_BEFORE_"+label, pick, frame["token"])
        ensure(valid["hit"] == primary["m4_native_receipt"]["hit"], valid)
        point = pick_request(pick, frame["token"])
        host.base.gui_qa(owner, label + "_BEGIN", f"import bpy\n{change}\nbpy.context.view_layer.update()\nprint('changed')", leaf)
        try:
            old = invoke(m4_rpc, leaf, "M4_PRIOR_FRAME_AFTER_" + label, point, tool=m4.TOOL, expect_error=None)
            denied = fail(rpc, leaf, "M6_ORIGINAL_REF_AFTER_"+label, target_args, marker)
            result[label] = {"m4_status": old.get("status"), "m4_reason": old.get("reason",old.get("error")),
                             "m6_rejected": denied.get("reason",denied.get("error")),"no_write": True}
        finally:
            host.base.gui_qa(owner, label + "_END", f"import bpy\n{undo}\nbpy.context.view_layer.update()\nprint('restored')", leaf)
    return result


def native_b(rpc, leaf, session, sources, owner, subject, before):
    current = sources["current"]
    view = current["views"]["front"]
    old = frozen_points(sources)
    found = {}
    with m4_client(leaf, owner) as observer:
        with optics(owner, leaf, view, "M4_COMPLETE_PICK_GROUP_OPTICS"):
            normal = m4_frame(observer, leaf, "M4_ACTUAL_FRONT", {"include_image": True, "response_detail": "full",
                              "query": {"mode": "native_appearance"}}, current)
            load_originals(rpc, leaf, session, sources, ("front", "oblique"))
            example = front_pick(normal, view, old["PRIMARY"]["record"])
            protected = front_pick(normal, view, old["PROTECTED"]["record"])
            offset = front_pick(normal, view, old["PRIMARY"]["record"], row_offset=2, column_offset=-3)
            put(leaf / "M4_ENGINEERING_REQUESTED_RASTERS.json", {"visible_current_front_frame": normal["token"],
                "primary": example, "protected": protected, "novel_offset": offset})
            for label, point in (("PRIMARY", example), ("PROTECTED", protected), ("OFFSET", offset)):
                result = native_pick(observer, leaf, "M4_" + label + "_FIRST_LAYER", point, normal["token"])
                raw_seed = packed_seed(result, sources)
                addresses, source = address(sources, raw_seed)
                evidence = verify_projection(result, addresses, normal, sources)
                found[label] = {"point": raw_seed, "address": addresses, "source": source, "reprojection": evidence,
                                "m4_native_receipt": result}
            foreign = {**normal["token"], "frame_identity": "0"*64}
            blocked = invoke(observer, leaf, "M4_FOREIGN_FRAME", pick_request(example, foreign), tool=m4.TOOL, expect_error=True)
            ensure("frame_not_registered_or_expired" in str(blocked), blocked)
            child = m4_frame(observer, leaf, "M4_SAME_TARGET_OBLIQUE", pick_request(example, normal["token"],
                             intent="alternate_oblique_native"), current, front=False)
            correspondence = child["body"]["oblique_observation"]
            ray, = correspondence["correspondences"]
            ensure(correspondence["status"] == "observed_same_surface" and correspondence["prior_frame"] == normal["token"] and
                   correspondence["new_frame"] == child["token"] != normal["token"] and ray["prior_pixel"] == example, correspondence)
            repick = native_pick(observer, leaf, "M4_OBLIQUE_ACTUAL_FIRST_LAYER", ray["new_pixel"], child["token"])
            seed = packed_seed(repick, sources)
            repick_addresses, updated = address(sources, seed)
            found["OBLIQUE"] = {"point": seed, "address": repick_addresses, "source": updated,
                                "reprojection": verify_projection(repick, repick_addresses, child, sources),
                                "m4_native_receipt": repick, "same_as_front_triangle": seed["face"] == found["PRIMARY"]["point"]["face"]}
        ensure(found["PRIMARY"]["point"]["face"] != found["OFFSET"]["point"]["face"] or
               found["PRIMARY"]["point"]["world_m"] != found["OFFSET"]["point"]["world_m"], "Offset reused point")
        put(leaf / "POINT_HANDBACK.json", found)
        for label, item in found.items():
            same = invoke(rpc, leaf, label+"_M6_CURRENT_NATIVE", request(session, item["address"], same=True))
            seed = item["point"]
            dist = float(np.linalg.norm(np.array(same["target"]["world"])-seed["world_m"]))*1000
            ensure(same["target"]["triangle"] == seed["face"] and dist < .008, same)
        protected = verify_point(rpc, leaf, session, "PROTECTED", found["PROTECTED"]["address"],
                                 found["PROTECTED"]["point"]["face"], transferable=False)
        verify_point(rpc, leaf, session, "PRIMARY", found["PRIMARY"]["address"], found["PRIMARY"]["point"]["face"])
        main = found["PRIMARY"]
        args = {**request(session, main["address"]), "op": "prepare_reference_trial", "strength": "moderate"}
        prepared = prepare_trial(rpc, leaf, "ONE_REAL_PREPARATION", args)
        actual = preview_finish(rpc, leaf, session, owner, subject, before, args, prepared, False)
        with optics(owner, leaf, view, "M4_MUTATION_CONTROLS_OPTICS"):
            mutations = mutation_controls(observer, rpc, owner, leaf, session, main, sources)
    return {"route":"M4 paired normal M6", "handoff": found, "document_and_mutation_controls": mutations,
            "protected": protected, "engineering_trial": actual}
