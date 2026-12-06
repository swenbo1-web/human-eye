"""Repair the experiment read only when an old public card survives by exact identity."""
import json


REJECTION = "incumbent_third_does_not_bind_real_public_ordinal"
VISIBLE = "verified_visible_native_surface"


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def card_identity(card):
    """Public display position is the sole field excluded from the identity."""
    return canonical({name: value for name, value in card.items() if name != "ordinal"})


def _public(rows):
    return (isinstance(rows, list) and len(rows) <= 4 and all(
        isinstance(row, dict) and type(row.get("ordinal")) is int and row["ordinal"] == i
        and isinstance(row.get("key"), list) for i, row in enumerate(rows, 1)))


def _camera_map(views):
    return {str(yaw): val.public() if hasattr(val, "public") else val for yaw, val in views.items()}


def resolve(a_choices, a_packet, views, *, stock, source_pins, registered_views,
            original_commit, original_packet, original_packet_sha256):
    """Read the existing exact source, generation, incumbent and two public decks."""
    def result(status, **values):
        return {"status": status, **values}

    if not (bool(source_pins) and canonical(stock.get("source_pins")) == canonical(source_pins)
            and bool(registered_views) and canonical(stock.get("registered_views")) == canonical(registered_views)
            and canonical(_camera_map(views)) == canonical(registered_views)):
        return result("source_or_registered_camera_unbound")
    if not (isinstance(original_packet_sha256, str) and len(original_packet_sha256) == 64
            and original_commit.get("packets_sha256") == original_packet_sha256
            and canonical(original_commit.get("choices", {}).get("C")) == canonical(a_choices)
            and canonical(original_packet) == canonical(a_packet) and len(a_choices) == 3):
        return result("original_A_commit_or_packet_unbound")
    old_public = stock.get("public")
    now = a_packet.get("public")
    if not (_public(old_public) and _public(now)):
        return result("invalid_original_or_current_public_deck")
    intent = a_choices[2]
    old = intent.get("original_public_ordinal")
    if old is None:
        return result("third_is_not_original_public_read")
    if type(old) is not int or not 3 <= old <= len(old_public):
        return result("original_public_ordinal_is_not_bound")
    previous = old_public[old - 1]
    key = intent.get("original_region_key")
    point = intent.get("reference")
    witnesses = previous.get("witnesses")
    if not (isinstance(point, dict) and point.get("status") == VISIBLE
            and isinstance(witnesses, list) and len(witnesses) > 0 and canonical(point) == canonical(witnesses[0])
            and canonical(key) == canonical(previous["key"])):
        return result("old_public_card_key_or_exact_anchor_unbound", original_ordinal=old)
    yaw = point.get("yaw")
    pixel = point.get("pixel_rc")
    view = registered_views.get(str(yaw))
    if not (type(yaw) is int and isinstance(view, dict) and isinstance(pixel, list) and len(pixel) == 2
            and all(type(value) is int for value in pixel) and 0 <= pixel[0] < view["height"] and 0 <= pixel[1] < view["width"]
            and any(field in intent for field in ("view", "registered_view"))
            and all(canonical(intent[field]) == canonical(view) for field in ("view", "registered_view") if field in intent)):
        return result("original_third_camera_or_pixel_unbound", original_ordinal=old)
    if key in [item.get("original_region_key") for item in a_choices[:2]]:
        return result("anchor_already_protected_by_first_two", original_ordinal=old)
    indexes = [i for i, item in enumerate(now, 1) if canonical(item["key"]) == canonical(key)]
    if len(indexes) != 1:
        return result("current_public_card_missing_or_ambiguous", original_ordinal=old, same_key_positions=indexes)
    current, = indexes
    if current < 3:
        return result("current_card_entered_protected_prefix", original_ordinal=old, current_ordinal=current)
    if card_identity(previous) != card_identity(now[current - 1]):
        return result("current_same_key_card_differs_beyond_ordinal", original_ordinal=old, current_ordinal=current)
    if current == old:
        return result("already_at_original_public_ordinal", original_ordinal=old, current_ordinal=current)
    return result("proved_current_ordinal_remap", original_ordinal=old, current_ordinal=current,
                  all_fields_equal_except_public_ordinal=True)


def prepare(frozen_prepare, a_choices, a_packet, selected, views, **context):
    """Run the frozen path first, and use an effective ordinal only in the B read."""
    unchanged = frozen_prepare(a_choices, a_packet, selected, views)
    if unchanged["decision"]["reason"] != REJECTION:
        return unchanged, {"status": "original_route_preserved"}
    try:
        proof = resolve(a_choices, a_packet, views, **context)
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return unchanged, {"status": "missing_or_malformed_route_evidence"}
    if proof["status"] != "proved_current_ordinal_remap":
        return unchanged, proof
    corrected = [*a_choices[:2], {**a_choices[2], "original_public_ordinal": proof["current_ordinal"]}]
    b_read = frozen_prepare(corrected, a_packet, selected, views)
    if b_read["decision"]["changed"] is not True:
        return unchanged, {**proof, "B_native_refusal": b_read["decision"]["reason"]}
    new_packet = b_read["packets"]["B"]
    if not (b_read["choices"]["B"][:2] == a_choices[:2] and new_packet["public"][:2] == a_packet["public"][:2]
            and all(len(new_packet[deck]) == len(a_packet[deck]) for deck in ("public", "details"))):
        return unchanged, {**proof, "B_native_refusal": "protected_route_counts_or_prefix_would_change"}
    # The repair is an internal address translation for B only.
    b_read["choices"]["A"] = a_choices
    b_read["packets"]["A"] = a_packet
    return b_read, proof
