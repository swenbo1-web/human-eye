# Local refinement in an editable copy

Use the ordinary scene observation first. Request a clearer view when another surface hides the main skin or when the available facts cannot distinguish surface, shading and lighting. Keep shape when the observed issue is lighting alone.

1. Call `human_eye_local_refine` with the editable `session_id`, `op=bind`, the complete current `region_ref`, `evidence_ref`, `layer=shape_key`, `goal=repair_dent` and the registered `protect` names.
2. Preview `edit=repair_dent` and `strength=light` with the returned `scope_ref`. The plugin estimates a connected skin surface, distributes bounded displacement and keeps the geometry when it cannot establish a coherent dent. Read the reason in a `no_repair` reply. Use `subtle` on the same scope to try a smaller change from the original shape. Select `lift_dent` at bind with `direction=surface_outward` on preview for the existing fixed lift.
3. Run `view_preview` for the current `preview_ref` to see the same-camera before and current front and oblique crops. Use `view_set=portrait` for a wider view. Run numeric `review` before or after looking. After reducing or recreating a draft, use its new reference and assess expression in the inspected pose.
4. Revert the specific preview if the result should be dropped. To keep it, commit the exact `preview_ref` and passing `review_ref` with a stable `operation_id` and `delivery=save_copy_and_reopen`. After an interrupted response, reuse that same operation identity and arguments. Reopen the saved copy to verify the visible shape and editable key.

When independent verification is enabled, the commit reply means saved. Call `verify_delivery` with the same `operation_id` for the true reopened file, named key, and effective geometry verdict. An unresolved or failed verdict does not qualify as verified.
