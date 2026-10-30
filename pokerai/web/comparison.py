"""Action-by-action sensitivity to opponent assumptions at one fixed node."""


def comparison_rows(reference, selected):
    def by_action(result):
        return {action["id"]: action for action in result["actions"] + result["other_actions"]}
    before, after = by_action(reference), by_action(selected)
    if before.keys() != after.keys():
        raise RuntimeError("Opponent comparison requires the same legal actions")
    rows, other = [], []
    for action_id in sorted(before):
        first, second = before[action_id], after[action_id]
        row = {"id": action_id, "label": second["label"], "reference": first, "selected": second,
               "frequency_delta_pp": 100 * (second["frequency"] - first["frequency"]),
               "ev_shift_bb": second["ev_bb"] - first["ev_bb"]}
        (other if action_id >= 2 and first["frequency"] == second["frequency"] == 0 else rows).append(row)
    return rows, other
