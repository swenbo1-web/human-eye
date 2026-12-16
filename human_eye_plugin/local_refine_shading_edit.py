"""Optional Blender UI for a previously authored Human Eye shading stroke."""

import bpy

from . import local_refine_shading_native as shading


bl_info = {
    "name": "Human Eye Local Shading",
    "description": "Reversibly control the local shading stroke already saved with this mesh",
    "author": "Human Eye",
    "version": (0, 7, 0),
    "blender": (5, 2, 0),
    "location": "Object Data Properties > Human Eye Local Shading",
    "category": "Mesh",
}


class HUMAN_EYE_OT_local_shading(bpy.types.Operator):
    """Apply or undo only the corner-normal rows in this existing stroke"""

    bl_idname = "object.human_eye_local_shading"
    bl_label = "Switch Local Shading"
    bl_options = {"REGISTER", "UNDO"}

    enable: bpy.props.BoolProperty(name="Enable shading", default=True)

    @classmethod
    def poll(cls, context):
        return shading.is_stroke(context.object) and context.object.mode == "OBJECT"

    def execute(self, context):
        try:
            shading.toggle(context.object, shading.LAYER_NAME, self.enable)
        except (ValueError, RuntimeError) as error:
            detail = {
                "shading_editable_stroke_corner_conflict": "These corners were edited again. Your current mesh was kept.",
                "shading_editable_stroke_topology_changed": "Mesh corner identities or hard edges changed. Your current mesh was kept.",
                "shading_native_custody_unqualified": "Use a local, single-user mesh in Object Mode. Your current mesh was kept.",
                "shading_native_corner_mapping_changed": "A modifier changed the corner mapping. Your current mesh was kept.",
                "shading_editable_stroke_outside_or_geometry_changed": "This switch would change other corners. The previous state was restored.",
            }.get(str(error), str(error))
            self.report({"WARNING"}, detail)
            return {"CANCELLED"}
        self.report({"INFO"}, "Local shading enabled" if self.enable else "Local shading disabled")
        return {"FINISHED"}


class DATA_PT_human_eye_local_shading(bpy.types.Panel):
    bl_label = "Human Eye Local Shading"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return shading.is_stroke(context.object)

    def draw(self, context):
        layout = self.layout
        try:
            info = shading.stroke_info(context.object)
        except (ValueError, RuntimeError):
            layout.label(text="Saved stroke no longer matches this mesh", icon="ERROR")
            return
        layout.label(text=f"{info['corners']} saved corners")
        label = "Disable Local Shading" if info["enabled"] else "Enable Local Shading"
        button = layout.row()
        button.enabled = context.object.mode == "OBJECT" and context.object.data.users == 1
        button.operator(HUMAN_EYE_OT_local_shading.bl_idname, text=label).enable = not info["enabled"]


_CLASSES = HUMAN_EYE_OT_local_shading, DATA_PT_human_eye_local_shading


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
