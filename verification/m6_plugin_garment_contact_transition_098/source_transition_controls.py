"""Exercise lattice search and speed classification without any asset input."""

from human_eye_plugin import posed_garment_repair_transition as transition


def brackets():
    left = transition.tick(20.25) + 5
    right = transition.tick(20.75) - 9
    tested = {}

    def relation(index):
        state = transition.CONTACT if left <= index <= right else (
            "encoded_contact_uncertain" if index in (left - 1, right + 1) else "clear")
        tested[index] = state
        return state

    discovered = transition.bracket_rows([20., 20.25, 20.5, 20.75, 21.], relation)
    assert discovered["entry"] == [transition.frame_at(left - 1), transition.frame_at(left)]
    assert discovered["exit"] == [transition.frame_at(right), transition.frame_at(right + 1)]
    assert all(index in tested for center in (left, right) for index in range(center - 3, center + 4))
    return discovered, tested


def motion():
    discovered, tested = brackets()
    rows = []
    for index in sorted(tested):
        frame = transition.frame_at(index)
        position = (frame - 20.) * .02
        rows.append({"frame": frame, "before_m": [[position, 0, 0]], "after_m": [[position, 0, 0]],
                     "before_cell_m": [[1e-10, 0., 0.]], "after_cell_m": [[1e-10, 0., 0.]]})
    original = transition.native_motion(rows, discovered, 30.)
    assert not any(group["observable_speed_increase"] for group in original.values())
    first = next(row for row in rows if row["frame"] == discovered["entry"][1])
    first["after_m"][0][0] += 1e-6
    trial = transition.native_motion(rows, discovered, 30.)
    assert trial["entry"]["observable_speed_increase"] and not trial["exit"]["observable_speed_increase"]


if __name__ == "__main__":
    motion()
    print("098 source transition controls passed")
