"""Private, read-only direction readback inside the registered Blender scope."""
from time import perf_counter_ns
from uuid import uuid4

import bpy

SLOT = "_human_eye_direction_readback_047"
PANEL = "Human Eye 047"
TITLE = "风持 V21 · 眼下主皮肤"
CHOICES = {
    "outward": "表面向外提拉",
    "observe_only": "只观察／方向未定",
    "revoked": "撤回方向选择",
}


def holder():
    return bpy.app.driver_namespace.get(SLOT)


def identity(scope, spec):
    original = scope["original"].geometry()
    return {
        "session_id": scope["session"],
        "scope_ref": scope["ref"],
        "object": scope["obj_name"],
        "object_uid": scope["object_uid"],
        "source_triangle": spec["registration"]["source_triangle"],
        "region_id": spec["region_ref"]["region_id"],
        "frame": list(scope["frame"]),
        "base_geometry_sha256": original,
        "preview_ref": scope["active"],
        "current_geometry_sha256": scope.get("evaluated", original),
    }


def current(armed, *, check_deadline=False):
    from . import local_refine_native as native

    if armed["invalidated"] is not None:
        return False
    scope, spec = armed["scope"], armed["spec"]
    if native.state_for()["scope"] is not scope or identity(scope, spec) != armed["binding"]:
        armed["invalidated"] = "scope_or_draft_changed"
        return False
    try:
        registered, obj = native.bound_scope(native.state_for(), spec)
        native.verify_unchanged_context(registered, obj, spec, check_deadline=check_deadline)
    except (ValueError, RuntimeError) as error:
        armed["invalidated"] = str(error)
        return False
    return True


class HUMAN_EYE047_OT_choice(bpy.types.Operator):
    bl_idname = "human_eye047.direction_choice"
    bl_label = "选择本次只读方向"
    choice: bpy.props.EnumProperty(items=[(key, caption, "") for key, caption in CHOICES.items()])
    version: bpy.props.StringProperty()

    def execute(self, context):
        return {"CANCELLED"}

    def invoke(self, context, event):
        armed = holder()
        if (armed is None or context.window is None
                or str(context.window.as_pointer()) != armed["window"]
                or self.version != armed["version"]
                or context.area is None or context.area.type != "VIEW_3D"
                or context.region is None or context.region.type != "UI"
                or event.type not in {"LEFTMOUSE", "RET", "NUMPAD_ENTER", "SPACE"}
                or event.value not in {"PRESS", "RELEASE", "CLICK"}
                or armed["first_draw_ns"] is None
                or not current(armed)):
            self.report({"WARNING"}, "当前范围失效或缺少有效的界面选择")
            return {"CANCELLED"}
        armed["event"] = {"id": uuid4().hex, "source": "blender_panel_input",
                          "choice": self.choice, "at_ns": perf_counter_ns(),
                          "window": armed["window"], "version": armed["version"],
                          "event_type": event.type, "event_value": event.value}
        context.area.tag_redraw()
        return {"FINISHED"}


class HUMAN_EYE047_PT_direction(bpy.types.Panel):
    bl_idname = "HUMAN_EYE047_PT_direction"
    bl_label = "047 方向选择（只读）"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = PANEL

    @classmethod
    def poll(cls, context):
        armed = holder()
        return bool(armed and context.window and str(context.window.as_pointer()) == armed["window"])

    def draw(self, context):
        armed = holder()
        binding = armed["binding"]
        layout = self.layout
        layout.label(text=TITLE)
        layout.label(text=f"登记源面 {binding['source_triangle']}，帧 {binding['frame'][1]}")
        layout.label(text="当前为修前基准，选择不会提拉或保存。")
        labels = {"subtle": "轻微档", "light": "轻档", "moderate": "中档"}
        layout.label(text="已有档位：" + "、".join(labels[k] for k in armed["strengths"]))
        event = armed["event"]
        if armed["invalidated"] is not None:
            layout.label(text="范围已失效，方向未定。")
            return
        layout.label(text="当前：" + (CHOICES.get(event["choice"], "方向未定") if event else "方向未定"))
        col = layout.column(align=True)
        col.operator_context = "INVOKE_DEFAULT"
        for choice, caption in CHOICES.items():
            action = col.operator(HUMAN_EYE047_OT_choice.bl_idname, text=caption)
            action.choice = choice
            action.version = armed["version"]
        if armed["first_draw_ns"] is None:
            armed["first_draw_ns"] = perf_counter_ns()


def arm(scope, spec):
    if not hasattr(bpy.types, HUMAN_EYE047_PT_direction.__name__):
        bpy.utils.register_class(HUMAN_EYE047_OT_choice)
        bpy.utils.register_class(HUMAN_EYE047_PT_direction)
    windows = list(bpy.context.window_manager.windows)
    if len(windows) != 1:
        raise ValueError("local_refine_direction_demo_requires_one_owned_window")
    bpy.app.driver_namespace[SLOT] = {
        "scope": scope, "spec": dict(spec), "binding": identity(scope, spec),
        "strengths": list(spec["trial_limits"]["strengths"]), "window": str(windows[0].as_pointer()),
        "version": uuid4().hex, "armed_ns": perf_counter_ns(), "first_draw_ns": None,
        "event": None, "invalidated": None,
    }


def readback(armed, spec):
    reason = None
    event = None
    binding = None
    state = "undecided"
    view = {"panel": PANEL, "armed": False}
    strengths = list(spec["trial_limits"]["strengths"])
    if armed is None:
        reason = "no_enabled_region"
    else:
        view.update(armed=True, version=armed["version"], window=armed["window"], armed_ns=armed["armed_ns"],
                    first_draw_ns=armed["first_draw_ns"])
        if not current(armed):
            state, reason = "invalidated", armed["invalidated"]
        elif spec["session_id"] != armed["binding"]["session_id"] or spec["scope_ref"] != armed["binding"]["scope_ref"]:
            reason = "scope_mismatch"
        elif spec.get("preview_ref") != armed["binding"]["preview_ref"]:
            reason = "draft_mismatch"
        elif spec.get("strength") is not None and spec["strength"] not in armed["strengths"]:
            reason = "strength_outside_registered_range"
        else:
            binding = armed["binding"]
            event = armed["event"]
            state = event["choice"] if event is not None else state
    selected = state == "outward"
    return {"status": "direction_readback", "state": state, "reason": reason, "binding": binding, "event": event,
            "operation": "lift_dent" if selected else None, "direction": "surface_outward" if selected else None,
            "allowed_strengths": strengths, "requested_strength": spec.get("strength"),
            "read_only": True, "writes": 0, "execution_authority": False, "ui": view, "read_at_ns": perf_counter_ns()}


def dispatch_readonly(spec, host):
    from . import local_refine_native as native

    native.guard_deadline(spec)
    native.isolated_file(spec)
    op = spec["op"]
    if op == "read_direction":
        return readback(holder(), spec)
    if op not in {"bind", "measure"} or (op == "bind" and spec["goal"] != "lift_dent"):
        raise ValueError("local_refine_direction_demo_read_only")
    args = {key: value for key, value in spec.items() if key != "direction_readback"}
    result = native.dispatch(args, host)
    if op == "bind":
        arm(native.state_for()["scope"], spec)
    return result
