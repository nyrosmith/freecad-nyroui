# SPDX-License-Identifier: MIT
"""What the user is currently working on: edit mode and selection.

Used by all components that adapt to context (ribbon context tabs, ring menu).
"""

from dataclasses import dataclass, field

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


def active_workbench() -> str:
    """Name of the active workbench, e.g. "PartDesignWorkbench", or ""."""
    try:
        return Gui.activeWorkbench().name()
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


@dataclass
class Situation:
    """Snapshot of what the user works on, taken when a context menu opens."""

    edit_type: str = ""
    workbench: str = ""
    selection: str = "none"
    count: int = 0
    objects: list = field(default_factory=list)
    active_body: bool = False

    def objects_derive_from(self, types) -> bool:
        """True if there is a selection and every selected object derives from one of types."""
        if not self.objects:
            return False
        for obj in self.objects:
            try:
                if not any(obj.isDerivedFrom(t) for t in types):
                    return False
            except Exception:
                return False
        return True


def situation() -> Situation:
    """Edit mode, workbench, selection (kind, count, resolved objects) and active body in one call."""
    try:
        # resolve=1: the object that owns the picked element, e.g. the Pad of a face
        # picked through its Body, instead of the top-level container.
        selection = Gui.Selection.getSelectionEx("", 1)
    except Exception:
        selection = []
    count = 0
    objects = []
    for entry in selection:
        count += len(entry.SubElementNames) or 1
        objects.append(entry.Object)
    return Situation(
        edit_type=edit_type(),
        workbench=active_workbench(),
        selection=selection_kind(),
        count=count,
        objects=objects,
        active_body=active_object("pdbody") is not None,
    )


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
