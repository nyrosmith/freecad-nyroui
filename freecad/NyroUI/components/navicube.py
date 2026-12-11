# SPDX-License-Identifier: MIT
"""Makes FreeCAD's navigation cube less dominant over the 3D view.

Only through FreeCAD's NaviCube parameters, which every 3D view observes and
applies immediately: a smaller cube, fainter while the mouse is elsewhere,
without the axis cross, and in line with the overlay card below it. Colors
and font stay FreeCAD's. All changes go through ParamChanges and are undone
on deactivation.
"""

import FreeCAD as App

from ..core import settings
from ..core.params import ParamChanges

NAVICUBE = "User parameter:BaseApp/Preferences/NaviCube"
CUBE_SIZE = 112  # FreeCAD: 132; smaller renders the labels too coarsely
INACTIVE_OPACITY = 60  # percent while the mouse is not over the cube; FreeCAD: 50
TOP_RIGHT = 1  # FreeCAD's CornerNaviCube value (its default)
# Moves the cube's outer buttons onto the right edge of the overlay card and
# evens out the space above the cube and between cube and card (measured at
# CUBE_SIZE; FreeCAD places the card below the cube by the cube's size).
OFFSET_X = 4
OFFSET_Y = 2


class NaviCube:
    name = "navicube"

    def __init__(self):
        self._changes = ParamChanges()

    def activate(self) -> None:
        self._changes.set(NAVICUBE, "Integer", "CubeSize", CUBE_SIZE)
        self._changes.set(NAVICUBE, "Integer", "InactiveOpacity", INACTIVE_OPACITY)
        # The small axis cross next to the cube adds clutter; the cube's face
        # labels already show the orientation.
        self._changes.set(NAVICUBE, "Boolean", "ShowCS", False)
        if settings.overlay_enabled() and _default_position():
            self._changes.set(NAVICUBE, "Integer", "OffsetX", OFFSET_X)
            self._changes.set(NAVICUBE, "Integer", "OffsetY", OFFSET_Y)

    def deactivate(self) -> None:
        self._changes.restore()


def _default_position() -> bool:
    """True while the cube is where FreeCAD puts it by default: top right,
    without offsets of the user's own."""
    group = App.ParamGet(NAVICUBE)
    return (group.GetInt("CornerNaviCube", TOP_RIGHT) == TOP_RIGHT
            and group.GetInt("OffsetX", 0) == 0 and group.GetInt("OffsetY", 0) == 0)
