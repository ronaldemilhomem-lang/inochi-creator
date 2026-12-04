"""Reference for explicit edits of a prepared weight row in P05/R08.

SPDX-License-Identifier: BSD-2-Clause
"""

import math

import p05_geometry as geometry

MAX_INFLUENCES = 4
START = (.26, .25, .36, .13, 0.)
LOCKED = (0, 1)


def edit_weight(weights, target, value, locked=()):
    """Return a new row and a refusal reason, preserving the row on refusal.

    Influence indices are stable IDs for this experiment. Existing unlocked
    influences receive the remainder proportionally. A new influence needs a
    free slot. An unbound row needs a separate, explicit bind before editing.
    """
    original = tuple(weights)
    if not 1 <= len(original) <= geometry.MAX_HANDLES or any(
        not geometry.number(weight) or not 0 <= weight <= 1 for weight in original
    ):
        raise ValueError("invalid input weights")
    if any(type(index) is not int or not 0 <= index < len(original) for index in (target, *locked)):
        raise ValueError("invalid influence ID")
    if len(set(locked)) != len(locked) or not geometry.number(value) or not 0 <= value <= 1:
        raise ValueError("invalid locks or edit value")
    total = math.fsum(original)
    if total == 0:
        return original, "unbound"
    occupied = sum(weight > 0 for weight in original)
    if abs(total - 1) > .001 or occupied > MAX_INFLUENCES:
        raise ValueError("prepare a normalized row with at most four influences first")
    if target in locked:
        return original, "target_locked"
    if value == original[target]:
        return original, None
    free = 1.0 - math.fsum(original[index] for index in locked)
    if value > free:
        return original, "locked_budget"
    if original[target] == 0 and value > 0 and occupied == MAX_INFLUENCES:
        return original, "influence_limit"
    recipients = [i for i, weight in enumerate(original) if weight > 0 and i != target and i not in locked]
    remainder = free - value
    if not recipients and remainder > 0:
        return original, "no_unlocked_recipient"
    result = list(original)
    result[target] = value
    recipient_mass = math.fsum(original[i] for i in recipients)
    for i in recipients:
        result[i] = (original[i] / recipient_mass) * remainder
    return tuple(result), None


def replacement_sweep(steps=8):
    """Remove one influence explicitly, then introduce the replacement at zero."""
    edits = []
    for index in range(2 * steps + 1):
        if index <= steps:
            row, reason = edit_weight(START, 3, START[3] * (steps - index) / steps, LOCKED)
        else:
            row, reason = edit_weight(empty_slot, 4, START[3] * (index - steps) / steps, LOCKED)
        if reason:
            raise ValueError("unexpected refusal in replacement sweep: " + reason)
        if index == steps:
            empty_slot = row
        edits.append(row)
    return edits
