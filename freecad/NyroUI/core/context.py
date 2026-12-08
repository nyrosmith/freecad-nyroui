# SPDX-License-Identifier: MIT
"""What the user is currently working on: edit mode and selection.

Used by all components that adapt to context (ribbon context tabs, ring menu).
"""

import FreeCADGui as Gui

SELECTION_KINDS = ("face", "edge", "vertex", "object", "none")


def edit_type() -> str:
    """TypeId of the object in edit mode, e.g. "Sketcher::SketchObject", or ""."""
    doc = Gui.activeDocument()
    view_provider = doc.getInEdit() if doc else None
    try:
        return view_provider.Object.TypeId if view_provider is not None else ""
    except Exception:
        return ""


def selection_kind() -> str:
    """Kind of the first selected element: face, edge, vertex, object or none."""
    try:
        selection = Gui.Selection.getSelectionEx("", 0)
    except Exception:
        return "none"
    if not selection:
        return "none"
    for entry in selection:
        for name in entry.SubElementNames:
            element = name.rsplit(".", 1)[-1]
            for prefix, kind in (("Face", "face"), ("Edge", "edge"), ("Vertex", "vertex")):
                if element.startswith(prefix):
                    return kind
    return "object"
