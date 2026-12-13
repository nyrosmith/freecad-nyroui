# SPDX-License-Identifier: MIT
"""Recompute problems of the open documents, in plain words.

FreeCAD marks a failed object `Invalid` and keeps an English message
(`getStatusString()`, not translated). Everything that depends on it is not
recomputed and keeps a stale result. This module tells the two
apart: the *cause* is the invalid object, the others are *follow-up* errors
that go away with it. Known messages get a plain explanation and the action
that usually fixes them; unknown ones keep FreeCAD's text.

The report is shared: `Watcher`s rescan after a recompute or a deletion and
call back, readers use `report()` and `state()`.
"""

import re
from dataclasses import dataclass, field

import FreeCAD as App
from PySide import QtCore

from .i18n import QT_TRANSLATE_NOOP, translate

CAUSE, FOLLOW_UP = "cause", "follow_up"
# Problems core/fixes.py can say more about. NO_EFFECT is no recompute error:
# a feature of a body, or a Part cut, that changes nothing (wrong direction,
# copies beside the part, nothing chosen, tool beside the base).
ROUNDING_TOO_LARGE, OPEN_SKETCH, FORMULA, NO_EFFECT = "rounding", "open_sketch", "formula", "no_effect"
CONSTRAINTS, LOST_REFERENCE = "constraints", "lost_reference"
CELLS, MISSING_FILE, MISSING_INPUT, COMPOUND = "cells", "missing_file", "missing_input", "compound"
EDIT, EDIT_SKETCH, SHOW = "edit", "edit_sketch", "show"

LOST_PATTERN = (r"invalid (edge|face|vertex) link|subshape not found|missing (edge|face|vertex)|element not found"
                r"|shape index \d+ out of bound")
CONSTRAINT_PATTERN = r"conflicting constraints|redundant constraints"
CELLS_PATTERN = r"cells? failed|contains errors"
MISSING_FILE_PATTERN = r"link broken![\s\S]*\bfile: "
MISSING_INPUT_PATTERN = r"no object linked|linked object is not a part object|link broken"

# (pattern on the message, plain text, actions); the first match wins.
# Kept small and conservative: wrong advice is worse than FreeCAD's message.
RULES = (
    (r"wire is not closed|wires? (are|is) not closed|open wire",
     QT_TRANSLATE_NOOP("NyroUI", "The sketch is not closed"), (EDIT_SKETCH, SHOW)),
    (r"conflicting constraints",
     QT_TRANSLATE_NOOP("NyroUI", "Constraints in the sketch contradict each other"), (EDIT_SKETCH, SHOW)),
    (r"redundant constraints",
     QT_TRANSLATE_NOOP("NyroUI", "The sketch has redundant constraints"), (EDIT_SKETCH, SHOW)),
    (LOST_PATTERN,
     QT_TRANSLATE_NOOP("NyroUI", "Reference lost: the edge or face it was built on no longer exists"),
     (EDIT, SHOW)),
    (r"out of (the )?allowed scope",
     QT_TRANSLATE_NOOP("NyroUI", "Uses an object outside of its body"), (SHOW, EDIT)),
    (r"length of zero|total length of zero|too small",
     QT_TRANSLATE_NOOP("NyroUI", "A size is zero or too small"), (EDIT, SHOW)),
    (r"tip shape is empty",
     QT_TRANSLATE_NOOP("NyroUI", "The body is empty: its last feature has no result"), (SHOW,)),
    (r"linked shape object is empty|profile is empty",
     QT_TRANSLATE_NOOP("NyroUI", "The profile is empty: the sketch has no closed shape"), (EDIT_SKETCH, SHOW)),
    (r"no planar face",
     QT_TRANSLATE_NOOP("NyroUI", "Attached to something that is not a flat face"), (EDIT, SHOW)),
    (r"facemaker: result shape is null",
     QT_TRANSLATE_NOOP("NyroUI", "No face can be made: is the profile closed?"), (EDIT_SKETCH, SHOW)),
    (r"same amount of wires or vertices",
     QT_TRANSLATE_NOOP("NyroUI", "The sections do not match: each needs as many closed shapes and corners as the first"),
     (EDIT, SHOW)),
    (r"no mirror plane",
     QT_TRANSLATE_NOOP("NyroUI", "No mirror plane chosen"), (EDIT, SHOW)),
    (r"not enough shape objects",
     QT_TRANSLATE_NOOP("NyroUI", "Needs at least two shapes"), (EDIT, SHOW)),
    (r"multiple solids|more than one solid|not a single solid",
     QT_TRANSLATE_NOOP("NyroUI", "The result falls apart into several solids"), (EDIT, SHOW)),
    (r"no solid|does not intersect|resulting shape is (empty|null)",
     QT_TRANSLATE_NOOP("NyroUI", "The result is empty: the feature does not touch the body"), (EDIT, SHOW)),
    (r"null shape|shape is empty",
     QT_TRANSLATE_NOOP("NyroUI", "The result is empty"), (EDIT, SHOW)),
    (r"self.?intersect",
     QT_TRANSLATE_NOOP("NyroUI", "The shape intersects itself"), (EDIT_SKETCH, SHOW)),
    (r"property '[^']+' not found in",
     QT_TRANSLATE_NOOP("NyroUI", "A formula names something that does not exist"), (SHOW,)),
    (r"unit mismatch",
     QT_TRANSLATE_NOOP("NyroUI", "The units in a formula do not fit together"), (SHOW,)),
    (CELLS_PATTERN,
     QT_TRANSLATE_NOOP("NyroUI", "Cells of the spreadsheet have errors"), (EDIT, SHOW)),
    (MISSING_FILE_PATTERN,
     QT_TRANSLATE_NOOP("NyroUI", "The linked file cannot be found"), (SHOW,)),
    (MISSING_INPUT_PATTERN,
     QT_TRANSLATE_NOOP("NyroUI", "An input is missing: not chosen yet, or deleted"), (SHOW, EDIT)),
    (r"need at least two",
     QT_TRANSLATE_NOOP("NyroUI", "A loft needs at least two sections"), (EDIT, SHOW)),
    (r"no spine",
     QT_TRANSLATE_NOOP("NyroUI", "The sweep has no path"), (EDIT, SHOW)),
    (r"revolve axis intersects",
     QT_TRANSLATE_NOOP("NyroUI", "The axis crosses the sketch: choose another axis or move the sketch"),
     (EDIT, SHOW)),
    (r"finding axis failed",
     QT_TRANSLATE_NOOP("NyroUI", "The hole sketch needs circles or points as hole centers"), (EDIT_SKETCH, SHOW)),
    (r"no face selected",
     QT_TRANSLATE_NOOP("NyroUI", "No face chosen to extrude up to"), (EDIT, SHOW)),
    (r"no suitable edges",
     QT_TRANSLATE_NOOP("NyroUI", "No edges chosen"), (EDIT, SHOW)),
)
NO_EFFECT_TEXTS = {  # keys: the kinds of fixes.no_effect_kind()
    "directed": QT_TRANSLATE_NOOP("NyroUI", "Changes nothing: probably points the wrong way"),
    "copies": QT_TRANSLATE_NOOP("NyroUI", "Changes nothing: the copies miss the part"),
    "dress_up": QT_TRANSLATE_NOOP("NyroUI", "Changes nothing: no faces or edges chosen, or a size of zero?"),
    "cut": QT_TRANSLATE_NOOP("NyroUI", "Changes nothing: the tool does not touch the base"),
}
# OpenCascade often only says that it failed; for some types the reason is
# usually the same: (pattern, types, plain text, actions), checked before RULES.
ROUNDING = ("PartDesign::Fillet", "PartDesign::Chamfer", "Part::Fillet", "Part::Chamfer")
ROUNDING_TEXT = QT_TRANSLATE_NOOP("NyroUI", "The fillet or chamfer does not fit: size too large for the edge?")
BREP_FAILED = r"brep_api: command not done"
TYPE_RULES = (
    (BREP_FAILED, ROUNDING, ROUNDING_TEXT, (EDIT, SHOW)),
    (BREP_FAILED, ("Part::Loft", "PartDesign::AdditiveLoft", "PartDesign::SubtractiveLoft"),
     QT_TRANSLATE_NOOP("NyroUI", "The sections do not fit together: all closed, or all open?"), (EDIT, SHOW)),
    (BREP_FAILED, ("Part::Revolution",),
     QT_TRANSLATE_NOOP("NyroUI", "Cannot revolve: does the axis cross the profile?"), (EDIT, SHOW)),
    (BREP_FAILED, ("Part::Sweep", "PartDesign::AdditivePipe", "PartDesign::SubtractivePipe"),
     QT_TRANSLATE_NOOP("NyroUI", "Cannot sweep: is the profile too large for the bends of the path?"), (EDIT, SHOW)),
    (r"null shape", ("Part::Offset", "Part::Offset2D"),
     QT_TRANSLATE_NOOP("NyroUI", "The offset is too large for this shape"), (EDIT, SHOW)),
    # FreeCAD gives no message at all for some draft failures.
    (BREP_FAILED + r"|^$", ("PartDesign::Draft",),
     QT_TRANSLATE_NOOP("NyroUI", "Cannot apply the draft: angle too large for these faces?"), (EDIT, SHOW)),
)
TAPERED = ("PartDesign::Pad", "PartDesign::Pocket")
TAPER_TEXT = QT_TRANSLATE_NOOP("NyroUI", "Cannot extrude: taper angle too steep for this length?")


def _tapered(obj) -> bool:
    """A pad or pocket with a taper angle; OpenCascade fails on steep ones without saying why."""
    try:
        return obj.TypeId in TAPERED and any(
            abs(getattr(obj, name).Value) > 1e-9 for name in ("TaperAngle", "TaperAngle2") if hasattr(obj, name))
    except Exception:
        return False

ACTION_LABELS = {
    EDIT: QT_TRANSLATE_NOOP("NyroUI", "Edit"),
    EDIT_SKETCH: QT_TRANSLATE_NOOP("NyroUI", "Edit sketch"),
    SHOW: QT_TRANSLATE_NOOP("NyroUI", "Show"),
}


@dataclass
class Problem:
    obj: object
    message: str  # FreeCAD's own text
    text: str  # plain explanation (translated), or the message
    actions: tuple
    follow_ups: list = field(default_factory=list)  # labels of the objects failing because of it
    kind: str = ""  # ROUNDING_TOO_LARGE, OPEN_SKETCH, ... or ""
    since: str = ""  # name of the undo step after which it appeared, if one came in between

    key: tuple = ()  # (document, object, message); kept, so it stays valid once the object is deleted

    def __post_init__(self):
        self.key = (self.obj.Document.Name, self.obj.Name, self.message)


@dataclass
class Report:
    problems: list = field(default_factory=list)  # causes, in document order
    states: dict = field(default_factory=dict)  # {(document label, object label): CAUSE | FOLLOW_UP}

    def for_document(self, doc) -> list:
        return [p for p in self.problems if _document_of(p.obj) is doc]


def _document_of(obj):
    """The object's document, or None once it is deleted (until the next scan)."""
    try:
        return obj.Document
    except ReferenceError:
        return None


_report = Report()


def report() -> Report:
    return _report


def state(labels: tuple) -> str:
    """CAUSE, FOLLOW_UP or "" for (document label, object label), as the model tree knows items."""
    return _report.states.get(labels, "")


def explain(obj, message: str) -> tuple:
    """(plain text, actions) for an object's error message."""
    lowered = message.lower()
    if re.search(BREP_FAILED, lowered) and _tapered(obj):
        return translate(TAPER_TEXT), (EDIT, SHOW)
    for pattern, types, text, actions in TYPE_RULES:
        if obj.TypeId in types and re.search(pattern, lowered):
            return translate(text), actions
    for pattern, text, actions in RULES:
        if re.search(pattern, lowered):
            if EDIT_SKETCH in actions and sketch_of(obj) is None:
                actions = tuple(EDIT if a == EDIT_SKETCH else a for a in actions)
            return translate(text), actions
    first_line = message.strip().splitlines()[0] if message.strip() else translate("Recompute failed")
    return first_line, (EDIT, SHOW)


def kind_of(obj, message: str) -> str:
    lowered = message.lower()
    if re.search(BREP_FAILED, lowered) and obj.TypeId in ROUNDING:
        return ROUNDING_TOO_LARGE
    if re.search(RULES[0][0], lowered) and sketch_of(obj) is not None:
        return OPEN_SKETCH
    if "not found in" in lowered and "property binding" in lowered:
        return FORMULA
    if re.search(CONSTRAINT_PATTERN, lowered) and sketch_of(obj) is not None:
        return CONSTRAINTS
    if re.search(LOST_PATTERN, lowered):
        return LOST_REFERENCE
    if re.search(CELLS_PATTERN, lowered) and obj.isDerivedFrom("Spreadsheet::Sheet"):
        return CELLS
    if re.search(MISSING_FILE_PATTERN, lowered):
        return MISSING_FILE
    if re.search(MISSING_INPUT_PATTERN, lowered):
        return MISSING_INPUT
    if "allow compound" in lowered:
        return COMPOUND
    return ""


def sketch_of(obj):
    """The sketch to fix for `obj`: itself, or its profile."""
    if obj.isDerivedFrom("Sketcher::SketchObject"):
        return obj
    profile = getattr(obj, "Profile", None)
    linked = profile[0] if isinstance(profile, tuple) and profile else profile
    try:
        return linked if linked is not None and linked.isDerivedFrom("Sketcher::SketchObject") else None
    except Exception:
        return None


def scan() -> Report:
    """Rescans all open documents and replaces the shared report."""
    global _report
    result = Report()
    previous = {p.key: p for p in _report.problems}
    for doc in App.listDocuments().values():
        _scan_document(doc, result)
        _attribute(doc, result, previous)
    _report = result
    return result


_last_undo = {}  # document name -> (undo count, newest undo step) at the last scan


def undo_top(doc) -> tuple:
    try:
        newest = doc.UndoNames[0] if doc.UndoCount else ""
        # FreeCAD's own "… recompute" steps are no change of the user's.
        return (doc.UndoCount, "" if newest.lower().endswith("recompute") else newest)
    except Exception:
        return (0, "")


def _attribute(doc, result: Report, previous: dict) -> None:
    """A problem that is new while an undo step was added since the last scan
    probably comes from that step; known problems keep what they had."""
    top = undo_top(doc)
    changed = top != _last_undo.get(doc.Name)
    _last_undo[doc.Name] = top
    for problem in result.problems:
        if problem.obj.Document is not doc:
            continue
        old = previous.get(problem.key)
        if old is not None:
            problem.since = old.since
        elif changed and top[1]:
            problem.since = top[1]


def _is_invalid(obj) -> bool:
    try:
        return "Invalid" in obj.State
    except Exception:
        return False


def _scan_document(doc, result: Report) -> None:
    invalid = [o for o in doc.Objects if _is_invalid(o)]
    _scan_no_effect(doc, result)
    if not invalid:
        return
    invalid_names = {o.Name for o in invalid}
    causes = {}
    for obj in invalid:
        try:
            depends = {o.Name for o in obj.OutListRecursive}
        except Exception:
            depends = set()
        if depends & invalid_names:
            result.states[(doc.Label, obj.Label)] = FOLLOW_UP  # fails because of an earlier one
            continue
        message = obj.getStatusString()
        text, actions = explain(obj, message)
        causes[obj.Name] = Problem(obj, message, text, actions, kind=kind_of(obj, message))
        result.states[(doc.Label, obj.Label)] = CAUSE
    for obj in doc.Objects:
        # Not only `Touched` ones: an object that was fine before the cause broke
        # keeps its old, now stale result without being marked.
        if obj.Name in invalid_names or _is_container(obj):
            continue
        try:
            depends = obj.OutListRecursive
        except Exception:
            continue
        for dep in depends:
            if dep.Name in causes:
                causes[dep.Name].follow_ups.append(obj.Label)
                result.states[(doc.Label, obj.Label)] = FOLLOW_UP
                break
    for obj in invalid:  # follow-ups that are invalid themselves count for their cause too
        if obj.Name not in causes:
            for dep in obj.OutListRecursive:
                if dep.Name in causes:
                    causes[dep.Name].follow_ups.append(obj.Label)
                    break
    result.problems.extend(causes[o.Name] for o in invalid if o.Name in causes)


def _scan_no_effect(doc, result: Report) -> None:
    """Features of bodies, and Part cuts, that change nothing."""
    from . import fixes

    candidates = [o for body in doc.findObjects("PartDesign::Body") for o in body.Group]
    candidates += doc.findObjects("Part::Cut")
    for obj in candidates:
        if _is_invalid(obj):
            continue
        kind = fixes.no_effect_kind(obj)
        if kind:
            result.problems.append(Problem(obj, "", translate(NO_EFFECT_TEXTS[kind]), (EDIT, SHOW), kind=NO_EFFECT))


def _is_container(obj) -> bool:
    try:
        return obj.hasExtension("App::GroupExtension") or obj.isDerivedFrom("App::Origin")
    except Exception:
        return False


class _Observer:
    def __init__(self, on_change):
        self._on_change = on_change

    def slotRecomputedDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotDeletedObject(self, _obj):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotDeletedDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotUndoDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotRedoDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()


class Watcher(QtCore.QObject):
    """Rescans once after a recompute, deletion, undo or redo (FreeCAD sends
    several notifications for one recompute) and calls back."""

    def __init__(self, on_change):
        super().__init__()
        self._on_change = on_change
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._run)
        self._observer = _Observer(self._timer.start)
        App.addDocumentObserver(self._observer)
        scan()

    def _run(self) -> None:
        scan()
        self._on_change()

    def stop(self) -> None:
        self._timer.stop()
        if self._observer is not None:
            App.removeDocumentObserver(self._observer)
            self._observer = None
