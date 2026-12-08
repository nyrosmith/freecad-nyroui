# SPDX-License-Identifier: MIT
"""Width fitting for ribbon groups. Pure logic, no Qt.

Each group can be drawn at several reduction levels:
  -1 = all commands, including the ones that are not pinned,
   0 = pinned commands as configured, 1 = large buttons become medium,
   2 = all buttons small (icon only), 3 = the group collapses into one button.
Fitting starts at -1. When the available width is too small, the unpinned
commands give way first, in all groups, before any button shrinks. After
that groups are reduced one level at a time: groups with lower priority are
reduced completely before groups with higher priority are touched. Within
the same priority the least reduced group goes first and, among equals, the
rightmost. Important groups and groups on the left are therefore kept in
full as long as possible.
"""

MIN_LEVEL = -1
MAX_LEVEL = 3
LEVELS = range(MIN_LEVEL, MAX_LEVEL + 1)


def fit_levels(widths: list, available: int, priorities: list = None) -> list:
    """widths[i] maps each level of LEVELS to the width of group i."""
    priorities = priorities or [0] * len(widths)
    levels = [MIN_LEVEL] * len(widths)
    total = sum(w[MIN_LEVEL] for w in widths)
    while total > available:
        candidates = [i for i in range(len(widths)) if levels[i] < MAX_LEVEL]
        if not candidates:
            break
        index = min(candidates, key=lambda i: (levels[i] >= 0, priorities[i], levels[i], -i))
        total += widths[index][levels[index] + 1] - widths[index][levels[index]]
        levels[index] += 1
    # Unpinned commands that fit into the group's existing columns cost no
    # width: show them even when other groups had to be reduced.
    return [MIN_LEVEL if level == 0 and w[MIN_LEVEL] <= w[0] else level
            for level, w in zip(levels, widths)]
