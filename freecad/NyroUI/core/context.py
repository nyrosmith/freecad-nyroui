# SPDX-License-Identifier: MIT
"""What the user is currently working on: edit mode and selection.

Used by all components that adapt to context (ribbon context tabs, ring menu).
"""

import FreeCADGui as Gui

SELECTION_KINDS = ("face", "edge", "vertex", "object", "none")


def edit_object():
    """The document object in edit mode, or None."""
    doc = Gui.activeDocument()
    view_provider = doc.getInEdit() if doc else None
    try:
        return view_provider.Object if view_provider is not None else None
    except Exception:
        return None


def edit_type() -> str:
    """TypeId of the object in edit mode, e.g. "Sketcher::SketchObject", or ""."""
    doc = Gui.activeDocument()
    view_provider = doc.getInEdit() if doc else None
    try:
        return view_provider.Object.TypeId if view_provider is not None else ""
    except Exception:
        return ""


def active_object(kind: str):
    """The active container of the active view, e.g. kind "pdbody" or "part"; None if none."""
    doc = Gui.activeDocument()
    view = doc.activeView() if doc else None
    get_active = getattr(view, "getActiveObject", None)
    if get_active is None:
        return None
    try:
        found = get_active(kind)
    except Exception:
        return None
    # Some FreeCAD versions return (object, parent, subname).
    return found[0] if isinstance(found, tuple) and found else found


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
