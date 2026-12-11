# SPDX-License-Identifier: MIT
"""Width fitting for ribbon groups. Pure logic, no Qt.

Each group can be drawn at several reduction levels:
  0 = as configured, 1 = large buttons become medium,
  2 = all buttons small (icon only), 3 = the group collapses into one button.
At levels 0-2 a group shows its pinned commands; the others ("extras") are
in the menu behind its title. If the setting "show unpinned" is on, extras
are also shown when there is room.

fit_levels: when the available width is too small, groups are reduced one
level at a time (without extras). Groups with lower priority are reduced
completely before groups with higher priority are touched. Within the same
priority the least reduced group goes first and, among equals, the
rightmost. Important groups and groups on the left are therefore kept in
full as long as possible.

fit_extras: the width that is left afterwards goes to extras, important
groups and groups on the left first. Extras that fit into a group's existing
columns cost nothing and are always shown.
"""

MAX_LEVEL = 3
LEVELS = range(MAX_LEVEL + 1)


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


def fit_extras(levels: list, widths: list, extra_widths: list, available: int,
               priorities: list = None) -> list:
    """extra_widths[i][level] is the width of group i with its extras at that
    level (levels below MAX_LEVEL), or None if the group has no extras."""
    priorities = priorities or [0] * len(widths)
    room = max(available - sum(w[level] for w, level in zip(widths, levels)), 0)
    shown = [False] * len(widths)
    for i in sorted(range(len(widths)), key=lambda i: (-priorities[i], i)):
        if extra_widths[i] is None or levels[i] >= MAX_LEVEL:
            continue
        cost = extra_widths[i][levels[i]] - widths[i][levels[i]]
        if cost <= room:
            shown[i] = True
            room -= max(cost, 0)
    return shown
