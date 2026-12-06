"""Adversarial checks for the exact archived-card ordinal translation.

Every branch uses the already disclosed, failed route and the same packet constructor.
There are no optical constructors or probes here.
"""

from copy import deepcopy


ORIGINAL_REFUSAL = "incumbent_third_does_not_bind_real_public_ordinal"
DECK_REFUSAL = "invalid_or_overbudget_original_deck_kept_A"


def _expect(condition, message):
    if not condition:
        raise ValueError(message)


def _deck_body(packet):
    """Accept either a canonical deck or its sealed packet envelope."""
    if "public" in packet:
        return packet
    if "C" in packet:
        return packet["C"]
    return packet["arms"]["C"]


def _mirror_packet(item):
    sealed = _deck_body(item["context"]["original_packet"])
    sealed["public"] = deepcopy(item["packet"]["public"])


def _mirror_choice(item):
    item["context"]["original_commit"]["choices"]["C"] = deepcopy(item["choices"])


def negatives(data, selected, invoke):
    """Verify each mutation stays on the old refusal without consuming an opening."""
    incumbent = data["choices"][2]
    original = incumbent["original_public_ordinal"] - 1
    current_positions = [
        position for position, card in enumerate(data["packet"]["public"])
        if card["key"] == incumbent["original_region_key"]
    ]
    _expect(len(current_positions) == 1, "disclosed counterexample must have one current exact-card key")
    current = current_positions[0]
    _expect(2 <= original != current and current >= 2, "controls require a nonprefix display ordinal change")
    old_positive, positive_proof = invoke(data, selected)
    _expect(old_positive["decision"]["changed"] is True, "fault controls require the genuine repaired route first")
    before = deepcopy({key: data[key] for key in ("choices", "packet", "context", "views")})
    outcomes = {}

    def test(name, perturb, *, reasons=(ORIGINAL_REFUSAL,)):
        altered = {**data, **{key: deepcopy(value) for key, value in before.items()}}
        perturb(altered)
        packet, proof = invoke(altered, selected)
        choice, arms = packet["choices"], packet["packets"]
        _expect(
            packet["decision"]["changed"] is False
            and packet["decision"]["reason"] in reasons
            and choice["A"] == choice["B"] == altered["choices"]
            and arms["A"] == arms["B"] == altered["packet"],
            f"{name} accepted altered provenance or failed to preserve exact A",
        )
        outcomes[name] = {
            "pass": True,
            "old_refusal": packet["decision"]["reason"],
            "bridge_status": proof["status"],
            "added_optical_reads": 0,
        }

    def stale_generation(item):
        item["context"]["source_pins"][0]["sha256"] = "0" * 64

    def shifted_camera(item):
        camera = item["views"][str(incumbent["reference"]["yaw"])]
        camera["world_step_per_pixel"] *= 2.0

    def mismatched_capture_camera(item):
        camera = item["context"]["registered_views"][str(incumbent["reference"]["yaw"])]
        camera["camera_range_before_aim_point"] += 0.5

    def wrong_source_index(item):
        archived = item["context"]["stock"]["public"]
        alternate = next(index for index, card in enumerate(archived) if card["key"] != incumbent["original_region_key"])
        archived[original] = {**deepcopy(archived[alternate]), "ordinal": original + 1}

    def forged_original_read_ordinal(item):
        item["choices"][2]["original_public_ordinal"] = 2
        _mirror_choice(item)

    def changed_committed_anchor(item):
        item["choices"][2]["reference"]["pixel_rc"][1] += 1
        _mirror_choice(item)

    def same_key_modified_current_point(item):
        item["packet"]["public"][current]["witnesses"][0]["camera_ray_distance_world"] += 0.25
        _mirror_packet(item)

    def same_key_modified_current_evidence(item):
        card = item["packet"]["public"][current]
        card["proposal"]["interpretation"] = "counterexample_modified_evidence"
        _mirror_packet(item)

    def duplicate(item):
        deck = item["packet"]["public"]
        deck[original] = {**deepcopy(deck[current]), "ordinal": original + 1}
        _mirror_packet(item)

    def shadow(item):
        duplicate(item)
        item["packet"]["public"][original]["proposal"]["score"] += 0.25
        _mirror_packet(item)

    def moved_to_prefix(item):
        deck = item["packet"]["public"]
        deck[1], deck[current] = deck[current], deck[1]
        for index in (1, current):
            deck[index]["ordinal"] = index + 1
        _mirror_packet(item)

    def wrong_committed_packet_sha(item):
        item["context"]["original_packet_sha256"] = "0" * 64

    test("stale_source_generation", stale_generation)
    test("changed_current_registered_camera", shifted_camera)
    test("changed_claimed_capture_camera", mismatched_capture_camera)
    test("wrong_original_stock_public_entry", wrong_source_index)
    test("forged_original_public_ordinal", forged_original_read_ordinal)
    test("same_key_modified_committed_anchor", changed_committed_anchor)
    test("same_key_modified_current_point", same_key_modified_current_point)
    test("same_key_modified_current_evidence", same_key_modified_current_evidence)
    test("duplicate_original_card_on_current_deck", duplicate, reasons=(ORIGINAL_REFUSAL, DECK_REFUSAL))
    test("same_key_shadow_card_on_current_deck", shadow, reasons=(ORIGINAL_REFUSAL, DECK_REFUSAL))
    test("original_card_relocated_to_protected_prefix", moved_to_prefix)
    test("wrong_old_packet_commitment_digest", wrong_committed_packet_sha)
    _expect(all(data[key] == value for key, value in before.items()), "controls mutated the intact disclosed input")
    return {"pass": True, "unmutated_positive_status": positive_proof["status"],
            "counterexample_count": len(outcomes), "controls": outcomes,
            "added_optical_reads": 0}
