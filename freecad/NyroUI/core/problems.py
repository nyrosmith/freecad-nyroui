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
import time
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
OPEN_PATTERN = r"wire is not closed|wires? (are|is) not closed|open wire"
ROUNDING_FAILED = r"fillet operation failed|fillet not possible on selected shapes|chamfer failed|failed to create chamfer"
CONSTRAINT_PATTERN = r"conflicting constraints|redundant constraints"
CELLS_PATTERN = r"cells? failed|contains errors"
MISSING_FILE_PATTERN = r"link broken![\s\S]*\bfile: "
MISSING_INPUT_PATTERN = r"no object linked|linked object is not a part object|link broken"

# (pattern on the message, plain text, actions); the first match wins.
# Kept small and conservative: wrong advice is worse than FreeCAD's message.
RULES = (
    # Specific messages of PartDesign and Part features first (texts from FreeCAD 26.3's libraries).
    (r"(pad|pocket) with a total length of zero",
     QT_TRANSLATE_NOOP("NyroUI", "The length is zero: enter a length"), (EDIT, SHOW)),
    (r"revolution with zero angle|angle of revolution too small|angle value is invalid",
     QT_TRANSLATE_NOOP("NyroUI", "The angle is zero: enter an angle"), (EDIT, SHOW)),
    (r"angle of revolution too large",
     QT_TRANSLATE_NOOP("NyroUI", "The angle is larger than a full turn"), (EDIT, SHOW)),
    (r"two revolution angles cancel each other",
     QT_TRANSLATE_NOOP("NyroUI", "The two angles cancel each other out"), (EDIT, SHOW)),
    (r"fillet radius must be greater than zero|size must be greater than zero",
     QT_TRANSLATE_NOOP("NyroUI", "The size is zero: enter a size"), (EDIT, SHOW)),
    (ROUNDING_FAILED,
     QT_TRANSLATE_NOOP("NyroUI", "The fillet or chamfer does not fit: size too large for the edge?"), (EDIT, SHOW)),
    (r"axis must not be (parallel|perpendicular) to the sketch plane|cannot project an axis perpendicular"
     r"|cannot project the axis because the profile is not planar",
     QT_TRANSLATE_NOOP("NyroUI", "The axis does not fit the sketch: choose an axis in the sketch plane"),
     (EDIT, SHOW)),
    (r"direction is orthogonal to sketch's normal",
     QT_TRANSLATE_NOOP("NyroUI", "The direction lies in the sketch plane: choose one that leaves it"), (EDIT, SHOW)),
    (r"intersecting sketch entities",
     QT_TRANSLATE_NOOP("NyroUI", "The sketch has crossing lines or several separate areas"), (EDIT_SKETCH, SHOW)),
    (r"could not create face from sketch|creating a face from sketch failed|cannot make face from profile"
     r"|failed to create (a )?face (from|for) wire|failed to make face for sketch|could not revolve the sketch",
     QT_TRANSLATE_NOOP("NyroUI", "No face can be made from the sketch: is it closed and free of crossings?"),
     (EDIT_SKETCH, SHOW)),
    (r"no features selected to be (mirrored|patterned|transformed)",
     QT_TRANSLATE_NOOP("NyroUI", "No features chosen to copy"), (EDIT, SHOW)),
    (r"no direction reference specified|no rotation axis reference specified|no valid axis specified"
     r"|reference axis is invalid",
     QT_TRANSLATE_NOOP("NyroUI", "No direction or axis chosen"), (EDIT, SHOW)),
    (r"mirror face must be planar|mirror plane reference must be",
     QT_TRANSLATE_NOOP("NyroUI", "Mirror at a sketch axis, a flat face or a datum plane"), (EDIT, SHOW)),
    (r"neutral plane",
     QT_TRANSLATE_NOOP("NyroUI", "The draft needs a flat face as neutral plane"), (EDIT, SHOW)),
    (r"pull direction",
     QT_TRANSLATE_NOOP("NyroUI", "The draft needs a straight edge as pull direction"), (EDIT, SHOW)),
    (r"hole cut depth must be",
     QT_TRANSLATE_NOOP("NyroUI", "The counterbore or countersink is deeper than the hole"), (EDIT, SHOW)),
    (r"hole error: invalid (hole depth|countersink|drill point|drill point angle|taper angle)",
     QT_TRANSLATE_NOOP("NyroUI", "A size of the hole does not work: depth, countersink, drill point or taper"),
     (EDIT, SHOW)),
    (r"thread type is invalid|unsupported thread",
     QT_TRANSLATE_NOOP("NyroUI", "This thread setting is not supported"), (EDIT, SHOW)),
    (r"pipe could not be built|cannot sweep along empty spine",
     QT_TRANSLATE_NOOP("NyroUI", "Cannot sweep: is the profile too large for the bends of the path?"), (EDIT, SHOW)),
    (r"polygon of prism is invalid",
     QT_TRANSLATE_NOOP("NyroUI", "A polygon needs at least 3 sides"), (EDIT, SHOW)),
    (r"radius of cone cannot be negative",
     QT_TRANSLATE_NOOP("NyroUI", "A radius is negative"), (EDIT, SHOW)),
    (r"no (valid )?profile linked",
     QT_TRANSLATE_NOOP("NyroUI", "No sketch chosen as profile"), (EDIT, SHOW)),
    (r"linked object is not a sketch|linked shape object is not a wire",
     QT_TRANSLATE_NOOP("NyroUI", "The profile must be a sketch or a wire"), (EDIT, SHOW)),
    (r"no base feature linked|without basefeature|without base feature|basefeature link is not set",
     QT_TRANSLATE_NOOP("NyroUI", "Removes material, but the body has nothing before it"), (EDIT, SHOW)),
    (r"resulting shape is not a solid|base feature's shape is not a solid",
     QT_TRANSLATE_NOOP("NyroUI", "The result is not a solid: is the profile closed?"), (EDIT_SKETCH, SHOW)),
    (r"boolean operation failed|failed to perform boolean operation|fusion with base feature failed",
     QT_TRANSLATE_NOOP("NyroUI", "Cannot combine with the body: do the shapes only touch at a face or an edge?"),
     (EDIT, SHOW)),
    (r"edge must be a straight line, circle or arc",
     QT_TRANSLATE_NOOP("NyroUI", "Choose a straight edge, a circle or an arc"), (EDIT, SHOW)),
    (r"direction face must be planar|direction reference must be",
     QT_TRANSLATE_NOOP("NyroUI", "The direction must be a straight edge or a flat face"), (EDIT, SHOW)),
    (r"failed to make drafted extrusion",
     QT_TRANSLATE_NOOP("NyroUI", "Cannot extrude: taper angle too steep for this length?"), (EDIT, SHOW)),
    (r"cannot (extrude|mirror) empty shape|cannot sweep (empty profile|with empty)",
     QT_TRANSLATE_NOOP("NyroUI", "The input shape is empty"), (EDIT, SHOW)),
    (OPEN_PATTERN,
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
    (r"same amount of (inner )?wires",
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
# Warnings FreeCAD shows while a feature is edited that say more than their text;
# other warnings stay in FreeCAD's popup.
WARNING_RULES = (
    (r"failure while computing removed volume preview",
     QT_TRANSLATE_NOOP("NyroUI", "Removes nothing here: wrong direction, or beside the body?")),
    (r"empty thickness created",
     QT_TRANSLATE_NOOP("NyroUI", "No faces chosen for the thickness")),
)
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


_notice_count = 0


@dataclass
class Notice:
    """An error FreeCAD reported outside a recompute result (its notification
    popup), e.g. while a task dialog is open or from a macro. Shown like a
    problem, but without follow-ups, fixes or undo."""
    obj: object  # the notifier's object in the active document, or None
    message: str  # FreeCAD's own text (a traceback in full)
    text: str
    actions: tuple
    follow_ups: list = field(default_factory=list)
    kind: str = ""
    since: str = ""
    recompute: bool = False  # came as "Label: message", the recompute's own report of the object
    warning: bool = False  # a known warning (WARNING_RULES)
    key: tuple = ()

    def __post_init__(self):
        global _notice_count
        _notice_count += 1
        self.key = ("notice", _notice_count)  # every notice is new: shown even after × on an earlier one


def known_warning(message: str) -> bool:
    return any(re.search(pattern, message.lower()) for pattern, _text in WARNING_RULES)


def notices(rows: list, doc) -> list:
    """Notices for the error rows and known warnings of FreeCAD's popup
    ([(notifier, message)], newest first). A Python traceback (one row per line) becomes one notice
    named by its last line, the exception. A recompute error comes as
    "Label: message" without notifier; repeats end in " (3 times)"."""
    if any(m.startswith("Traceback (most recent call last)") for _n, m in rows):
        rows = [(rows[0][0], "\n".join(m for _n, m in reversed(rows)))]
    result = []
    for notifier, message in rows:
        message = re.sub(r" \(\d+ times\)$", "", message)
        recompute = False
        if "Traceback (most recent call last)" in message:
            obj, text = _notifier_object(notifier, doc), message.strip().splitlines()[-1]
        else:
            obj, message, recompute = _object_and_message(notifier, message, doc)
            warning = next((t for p, t in WARNING_RULES if re.search(p, message.lower())), None)
            text = translate(warning) if warning else explain(obj, message)[0]
        result.append(Notice(obj, message, text, (SHOW,) if obj is not None else (), recompute=recompute,
                             warning=known_warning(message)))
    return result


def _object_and_message(notifier: str, message: str, doc) -> tuple:
    """(object, message, True if it is the "Label: message" of a recompute).
    The label is looked up in the active document first, then in the others:
    a recompute reports for the document it ran in."""
    obj = _notifier_object(notifier, doc)
    if obj is None:
        match = re.match(r"^(.+?): (.+)$", message, re.DOTALL)
        named = _by_label(match.group(1), doc) if match else None
        if named is not None:
            return named, match.group(2), True
    return obj, message, False


def _by_label(label: str, doc):
    documents = [doc] if doc is not None else []
    documents += [d for d in App.listDocuments().values() if d is not doc]
    return next((found[0] for d in documents for found in [d.getObjectsByLabel(label)] if found), None)


def _plain(text: str) -> str:
    """Whitespace collapsed: the popup has line separators where the status has newlines."""
    return " ".join(text.split())


def _notifier_object(notifier: str, doc):
    """FreeCAD names the notifier by label, or as "Document#Object"."""
    if not notifier:
        return None
    if "#" in notifier:  # "Document#Object.Property"
        doc_name, name = notifier.split("#", 1)
        doc = App.listDocuments().get(doc_name, doc)
        return doc.getObject(name.split(".", 1)[0]) if doc is not None else None
    return (doc.getObject(notifier) if doc is not None else None) or _by_label(notifier, doc)


def repeats_recompute_error(notice, doc) -> bool:
    """True if the notice is the recompute error of an object, which the scan
    reports as a cause or counts as a follow-up (or which is fixed already:
    FreeCAD repeats an old row as "… (2 times)" later). Without object (a task
    dialog reports it so), any invalid object of the document with that message."""
    if notice.recompute:
        return True
    message = _plain(notice.message)
    candidates = [notice.obj] if notice.obj is not None else (doc.Objects if doc is not None else [])
    for obj in candidates:
        try:
            if _is_invalid(obj) and _plain(obj.getStatusString()) == message:
                return True
        except Exception:
            continue  # nosec B112 - deleted meanwhile
    return False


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
    """(plain text, actions) for an object's error message; obj may be None
    (a message without object: only the general rules, no actions)."""
    lowered = message.lower()
    if obj is None:
        text = next((t for pattern, t, _a in RULES if re.search(pattern, lowered)), None)
        return (translate(text), ()) if text else (_first_line(message), ())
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
    return (_first_line(message) if message.strip() else translate("Recompute failed")), (EDIT, SHOW)


def _first_line(message: str) -> str:
    return message.strip().splitlines()[0] if message.strip() else ""


def kind_of(obj, message: str) -> str:
    lowered = message.lower()
    if re.search(BREP_FAILED + "|" + ROUNDING_FAILED, lowered) and obj.TypeId in ROUNDING:
        return ROUNDING_TOO_LARGE
    if re.search(OPEN_PATTERN, lowered) and sketch_of(obj) is not None:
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
    _keep_explanation(result)
    _report = result
    return result


GENERIC = ("", "error")  # what a task dialog leaves as status of the feature it fails to preview


_explained = {}  # (document, object) -> (text, actions, kind) of its last specific error


def _keep_explanation(result: Report) -> None:
    """A feature opened in its task dialog fails with the bare status "Error":
    it keeps the explanation of its last specific error. That is forgotten once
    the object is up to date again (on opening, the task makes it only touched)."""
    for key in list(_explained):
        doc = App.listDocuments().get(key[0])
        obj = doc.getObject(key[1]) if doc is not None else None
        if obj is None or obj.State == ["Up-to-date"] or not obj.State:
            del _explained[key]
    for problem in result.problems:
        if problem.kind == NO_EFFECT:
            continue
        key = (problem.obj.Document.Name, problem.obj.Name)
        if problem.text.strip().lower() not in GENERIC and problem.text != translate("Recompute failed"):
            _explained[key] = (problem.text, problem.actions, problem.kind)  # specific, also from a type rule
        elif key in _explained:
            problem.text, problem.actions, problem.kind = _explained[key]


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


DETAILS_S = 1.5  # FreeCAD shows its popup a moment after the recompute that printed the messages
_last_recompute = -DETAILS_S


def recomputed_recently() -> bool:
    """True shortly after a recompute: messages without object then are its details."""
    return time.monotonic() - _last_recompute < DETAILS_S


def _recomputed() -> None:
    global _last_recompute
    _last_recompute = time.monotonic()


class _Observer:
    def __init__(self, on_change):
        self._on_change = on_change

    def slotRecomputedDocument(self, _doc):  # noqa: N802 - FreeCAD API
        _recomputed()
        self._on_change()

    def slotRecomputedObject(self, _obj):  # noqa: N802 - FreeCAD API
        _recomputed()
        self._on_change()  # a task dialog recomputes only its feature

    def slotDeletedObject(self, _obj):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotDeletedDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotUndoDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotRedoDocument(self, _doc):  # noqa: N802 - FreeCAD API
        self._on_change()


class Watcher(QtCore.QObject):
    """Rescans once after a recompute (of a document, or of one object as task
    dialogs do), deletion, undo or redo (FreeCAD sends several notifications
    for one recompute) and calls back."""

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
