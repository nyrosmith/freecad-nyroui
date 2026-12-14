# SPDX-License-Identifier: MIT
"""Width fitting for ribbon groups. Pure logic, no Qt.

A group is drawn at one of two levels:
  0 = as configured, 1 = collapsed into one button with a menu.
Buttons are never drawn smaller than configured, so the ribbon always looks
like its layout. At level 0 a group shows its pinned commands; the others
("extras") are in the menu behind its title. If the setting "show unpinned"
is on, extras are also shown when there is room.

fit_levels: when the available width is too small, groups collapse one at a
time (without extras). The collapse mode of a group ("auto", "last",
"never") decides first: "last" groups collapse only after all "auto" groups,
"never" groups not at all. Then lower priority goes first and, among equals,
the rightmost group. Important groups and groups on the left therefore stay
open as long as possible.

fit_extras: the width that is left afterwards goes to extras, important
groups and groups on the left first. Extras that fit into a group's existing
columns cost nothing and are always shown.
"""

MAX_LEVEL = 1
LEVELS = range(MAX_LEVEL + 1)
_COLLAPSE_ORDER = {"auto": 0, "last": 1}


def fit_levels(widths: list, available: int, priorities: list = None, collapse: list = None) -> list:
    """widths[i][level] is the width of group i at that level; collapse[i] is
    its collapse mode (default "auto")."""
    priorities = priorities or [0] * len(widths)
    collapse = collapse or ["auto"] * len(widths)
    levels = [0] * len(widths)
    total = sum(w[0] for w in widths)
    candidates = sorted((i for i in range(len(widths)) if collapse[i] in _COLLAPSE_ORDER),
                        key=lambda i: (_COLLAPSE_ORDER[collapse[i]], priorities[i], -i))
    for index in candidates:
        if total <= available:
            break
        total += widths[index][MAX_LEVEL] - widths[index][0]
        levels[index] = MAX_LEVEL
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
