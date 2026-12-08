# SPDX-License-Identifier: MIT
"""Width fitting for ribbon groups. Pure logic, no Qt.

Each group can be drawn at several reduction levels:
  0 = as configured, 1 = large buttons become medium,
  2 = all buttons small (icon only), 3 = the group collapses into one button.
When the available width is too small, groups are reduced one level at a
time. Groups with lower priority are reduced completely before groups with
higher priority are touched. Within the same priority the least reduced
group goes first and, among equals, the rightmost. Important groups and
groups on the left are therefore kept in full as long as possible.
"""

MAX_LEVEL = 3


def fit_levels(widths: list, available: int, priorities: list = None) -> list:
    """widths[i][level] is the width of group i at that level."""
    priorities = priorities or [0] * len(widths)
    levels = [0] * len(widths)
    total = sum(w[0] for w in widths)
    while total > available:
        candidates = [i for i in range(len(widths)) if levels[i] < MAX_LEVEL]
        if not candidates:
            break
        index = min(candidates, key=lambda i: (priorities[i], levels[i], -i))
        total += widths[index][levels[index] + 1] - widths[index][levels[index]]
        levels[index] += 1
    return levels
