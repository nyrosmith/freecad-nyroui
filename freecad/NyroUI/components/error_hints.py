# SPDX-License-Identifier: MIT
"""Understandable recompute errors: a pill at the top of the 3D view names
the object that failed, says why in plain words and offers the action that
usually fixes it (edit the sketch, edit the feature, show it).

Only causes are listed; objects that fail because of them are counted as
follow-up errors. With several causes the pill steps through them. It
disappears when the next recompute is clean; × hides it until a different
problem turns up. Hidden while the active tab is not a 3D view.

Errors FreeCAD reports in its notification popup (a task dialog that cannot
apply its values, a macro that fails) are shown here instead: the popup is
hidden, the notice gets the same plain explanation as a recompute problem or
FreeCAD's text, and goes after FreeCAD's notification time or with ×. A notice
that repeats a recompute problem is left out. In edit mode only the problems
of the object in edit and the notices are shown, as text: actions and fixes
would leave or contradict the open task.

Where core/fixes.py knows more, the pill says it and offers the fix: the
largest size a failed fillet or chamfer can have (searched once per problem,
after the pill is shown), or the open ends of a sketch, marked in the 3D view,
with a button that closes the gaps; for a formula with an unknown name the
property, the name and the closest existing one, with a button that corrects
it; for a pad or pocket that changes nothing, a button that tries the other
direction; for sketch constraints, which ones conflict or are redundant
(selected when the sketch opens, redundant ones removed by a click); for a
lost reference, which edge or face is gone and a button to choose a new one;
for spreadsheet cells with errors, the first cells and why, and a button that
opens the sheet at the first one, or corrects a misspelt name in it; for a
body that does not allow several solids, a button that allows them; for a
link into a file that cannot be found, the file and a button to pick it; for
a missing input, which one is empty.
A problem that appeared right after an undo step says so ("after …") and
offers to undo it.
"""

import re

import FreeCAD as App
import FreeCADGui as Gui

from PySide import QtCore

from ..core import context, fixes, mainwindow, palette, problems
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from .hud import TOP, Hud, alive, error_color
from .view_markers import Markers

WARNING = "⚠"
MAX_NOTICES = 10
NOTIFICATION_S = 20  # FreeCAD's default notification time


class _EditObserver:
    def __init__(self, on_change):
        self._on_change = on_change

    def slotInEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotResetEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._on_change()


class ErrorHints:
    name = "error_hints"

    def __init__(self):
        self._hud = None
        self._watcher = None
        self._edit_observer = None
        self._view_connection = None
        self._dismissed = frozenset()
        self._index = 0
        self._shown = []
        self._largest = {}  # problem key -> largest working size or None, once searched
        self._markers = Markers()
        self._reverse_failed = set()  # problem keys for which the other direction did not help
        self._notices = []  # problems.Notice, newest first
        self._popup = None
        self._expiry = QtCore.QTimer()
        self._expiry.setSingleShot(True)
        self._expiry.timeout.connect(self._expire)

    def activate(self) -> None:
        from ..core import settings

        if not settings.error_hints_enabled():
            return
        self._hud = Hud(TOP, tone="error")
        self._watcher = problems.Watcher(self._refresh)
        self._edit_observer = _EditObserver(self._refresh)
        Gui.addDocumentObserver(self._edit_observer)
        self._view_connection = mainwindow.connect_view_activated(lambda *_a: self._refresh())
        self._popup = mainwindow.ErrorPopupWatcher(self._take_popup)
        self._refresh()

    def deactivate(self) -> None:
        if self._popup is not None:
            self._popup.stop()
            self._popup = None
        self._expiry.stop()
        self._notices = []
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if self._edit_observer is not None:
            Gui.removeDocumentObserver(self._edit_observer)
            self._edit_observer = None
        mainwindow.disconnect(self._view_connection)
        self._view_connection = None
        self._markers.clear()
        if self._hud is not None:
            if alive(self._hud):
                self._hud.stop()
            self._hud = None

    # Content -----------------------------------------------------------------------------

    def _current_problems(self) -> list:
        """Notices first, then the recompute problems of the active document;
        in edit mode only those of the object in edit."""
        doc = App.ActiveDocument
        found = problems.report().for_document(doc) if doc is not None else []
        editing = context.edit_object()
        # A notice that repeats a recompute error is dropped for good: it must not come back once that is fixed.
        self._notices = [n for n in self._notices
                         if not problems.repeats_recompute_error(n, doc) and not _about_edit(n, editing)]
        notices = [n for n in self._notices if n.obj is None or _document(n.obj) is doc]
        if editing is not None:
            found = [p for p in found if _same(p.obj, editing)]
        if any(p.kind == problems.NO_EFFECT for p in found):
            notices = [n for n in notices if not n.warning]  # "removes nothing" is said already
        return notices + found

    def _take_popup(self, rows: list) -> bool:
        """FreeCAD's popup shows errors or known warnings: they go into the
        pill, unless there is no 3D view to show it over. A popup with only
        other warnings or info stays FreeCAD's."""
        taken = [(n, m) for is_error, n, m in rows if is_error or problems.known_warning(m)]
        if not taken or self._hud is None or mainwindow.active_3d_view() is None:
            return False
        doc = App.ActiveDocument
        found = problems.notices(taken, doc)
        recompute = [n for n in found if problems.repeats_recompute_error(n, doc)]
        # Rows without object right after a recompute, or next to its report, are its details (the attacher's
        # "PositionBySupport: …", "Extrusion: …"): the scan names the object and why.
        details = bool(recompute) or problems.recomputed_recently()
        editing = context.edit_object()
        new = [n for n in found if n not in recompute and not _about_edit(n, editing)
               and not (details and n.obj is None and not n.warning)]
        if new:
            self._notices = (new + self._notices)[:MAX_NOTICES]
            self._expiry.start(_notification_ms())
        QtCore.QTimer.singleShot(0, self._refresh)  # after the scan of the recompute that reported it
        return True

    def _expire(self) -> None:
        if self._hud is not None and alive(self._hud) and self._hud.underMouse():
            self._expiry.start(_notification_ms())  # being read
            return
        self._notices = []
        self._refresh()

    def _refresh(self) -> None:
        if self._hud is None:
            return
        if not alive(self._hud):
            self._hud = Hud(TOP, tone="error")
        found = self._current_problems()
        keys = frozenset(p.key for p in found)
        if keys != self._dismissed:
            self._dismissed = frozenset()  # a different problem: show again
        if [p.key for p in found] != [p.key for p in self._shown]:
            self._index = 0
        self._shown = found
        view = mainwindow.active_3d_view()
        if not found or self._dismissed or view is None:
            self._hud.hide()
            self._markers.clear()
            return
        self._index = min(self._index, len(found) - 1)
        self._build(found[self._index], len(found))
        self._hud.show_over(view)

    def _build(self, problem, count: int) -> None:
        hud = self._hud
        hud.clear()
        hud.add_icon(WARNING)
        text = problem.text
        if problem.kind == problems.ROUNDING_TOO_LARGE and self._largest.get(problem.key) is not None:
            text = translate("Too large for its edges")  # the size that works follows
        tooltip = "%s\n\nFreeCAD: %s" % (problem.text, problem.message.strip()) if problem.message else problem.text
        label = _label(problem.obj)
        hud.add_text("<b>%s</b>: %s" % (_escape(label), _escape(text)) if label else _escape(text), tooltip)
        self._markers.clear()
        editing = context.edit_object() is not None  # what fixes say, but no buttons: the open task holds the values
        fix = None  # (button text, callback, tooltip)
        if problem.kind == problems.ROUNDING_TOO_LARGE:
            fix = self._rounding_fix(problem)
        elif problem.kind == problems.OPEN_SKETCH:
            fix = self._open_sketch_fix(problem)
        elif problem.kind == problems.FORMULA:
            fix = self._formula_fix(problem)
        elif problem.kind == problems.NO_EFFECT:
            fix = self._direction_fix(problem)
        elif problem.kind == problems.CONSTRAINTS:
            fix = self._constraint_fix(problem)
        elif problem.kind == problems.LOST_REFERENCE:
            fix = self._reference_fix(problem)
        elif problem.kind == problems.CELLS:
            fix = self._cells_fix(problem)
        elif problem.kind == problems.MISSING_FILE:
            fix = self._file_fix(problem)
        elif problem.kind == problems.MISSING_INPUT:
            fix = self._input_fix(problem)
        elif problem.kind == problems.COMPOUND:
            fix = self._compound_fix(problem)
        if editing:
            fix = None
        undo = None if editing else self._undo_info(problem)
        if problem.follow_ups:
            hud.add_separator()
            label = hud.add_text(translate("%d follow-up errors") % len(problem.follow_ups)
                                 if len(problem.follow_ups) != 1 else translate("1 follow-up error"))
            label.setObjectName("NyroUIHudLabel")
            label.setToolTip(translate("Fail only because of this one:") + "\n" + "\n".join(problem.follow_ups))
        if undo is not None:
            hud.add_separator()
            hud.add_label(translate("after “%s”") % _escape(undo))
        if fix is not None:
            hud.add_button(fix[0], fix[1], fix[2], primary=True)
        if undo is not None:
            hud.add_button(translate("Undo"), lambda d=problem.obj.Document: _undo(d),
                           translate("Undoes “%s”") % undo)
        for i, action in enumerate(() if editing else problem.actions):
            hud.add_button(translate(problems.ACTION_LABELS[action]),
                           lambda a=action, o=problem.obj: self._run(a, o), primary=fix is None and i == 0)
        if count > 1:
            hud.add_button("‹", lambda: self._step(-1), translate("Previous problem"))
            hud.add_label("%d/%d" % (self._index + 1, count))
            hud.add_button("›", lambda: self._step(1), translate("Next problem"))
        hud.add_close(self._dismiss)

    # Fixes -------------------------------------------------------------------------------

    def _rounding_fix(self, problem):
        if problem.key not in self._largest:
            # Searched after the pill is up: it takes a moment on large models.
            QtCore.QTimer.singleShot(0, lambda p=problem: self._search_largest(p))
            return None
        size = self._largest[problem.key]
        if size is None:
            return None
        text = fixes.length_text(size)
        self._hud.add_separator()
        self._hud.add_text(translate("works up to %s") % text)
        target = fixes.rounding_target(problem.obj)
        if target is None:
            return None  # a formula drives the size: there is no single value to set
        tooltip = translate("Sets the largest size that works for these edges")
        if target[0] is not problem.obj:
            tooltip = translate("Sets %s to %s, the largest size that works for these edges") % (
                "%s.%s" % (target[0].Label, target[1]), text)
        return (translate("Use %s") % text, lambda o=problem.obj, s=size: fixes.set_rounding(o, s), tooltip)

    def _search_largest(self, problem) -> None:
        if self._hud is None or problem.key in self._largest:
            return
        try:
            self._largest[problem.key] = fixes.largest_rounding(problem.obj)
        except Exception:
            self._largest[problem.key] = None  # deleted meanwhile, or OpenCascade gave up
        if self._largest[problem.key] is not None:
            self._refresh()

    def _open_sketch_fix(self, problem):
        sketch = problems.sketch_of(problem.obj)
        ends = fixes.open_ends(sketch)
        if not ends:
            return None
        self._markers.show(sketch.Document, ends, error_color(palette.current()))
        pairs = fixes.gap_pairs(sketch)
        self._hud.add_separator()
        count = translate("%d open ends") % len(ends) if len(ends) != 1 else translate("1 open end")
        if pairs:
            widest = max(d for _a, _b, d in pairs)
            count += " · " + translate("gap %s") % fixes.length_text(widest)
        self._hud.add_text(count, translate("Marked red in the 3D view"))
        if not pairs:
            return None
        label = translate("Close gap") if len(pairs) == 1 else translate("Close %d gaps") % len(pairs)
        return (label, lambda s=sketch, p=pairs: fixes.close_gaps(s, p),
                translate("Joins the open ends with coincident constraints"))

    def _formula_fix(self, problem):
        found = fixes.expression_fix(problem.obj, problem.message)
        if found is None:
            return None
        prop, unknown, suggestion, corrected = found
        self._hud.add_separator()
        self._hud.add_text(translate("%s: “%s” not found") % (_escape(prop), _escape(unknown)),
                           translate("Formula: %s") % next(
                               (e for p, e in problem.obj.ExpressionEngine if p.lstrip(".") == prop), ""))
        if not corrected:
            return None
        return (translate("Use %s") % suggestion,
                lambda o=problem.obj, p=prop, f=corrected: fixes.set_expression(o, p, f),
                translate("Formula becomes: %s") % corrected)

    def _direction_fix(self, problem):
        if not fixes.has_no_effect(problem.obj):  # not a pad, pocket, ...: no direction to reverse
            return None
        if problem.key in self._reverse_failed:
            self._hud.add_separator()
            self._hud.add_text(translate("the other direction does not help either"))
            return None
        return (translate("Reverse direction"), lambda p=problem: self._reverse(p),
                translate("Tries the other direction and keeps it if the feature then changes the part"))

    def _reverse(self, problem) -> None:
        if not fixes.try_reversed(problem.obj):
            self._reverse_failed.add(problem.key)
            self._refresh()

    def _undo_info(self, problem):
        """The undo step after which the problem appeared, if it is still the newest one."""
        if not problem.since:
            return None
        doc = problem.obj.Document
        try:
            newest = problems.undo_top(doc)[1]
        except Exception:
            return None
        return problem.since if problem.since and problem.since == newest else None

    def _constraint_fix(self, problem):
        sketch = problems.sketch_of(problem.obj)
        conflicting, redundant = fixes.bad_constraints(sketch)
        if not conflicting and not redundant:
            return None
        self._hud.add_separator()
        if conflicting:
            names = [fixes.constraint_text(sketch, n) for n in conflicting]
            self._hud.add_text(translate("in conflict: %s") % _escape(", ".join(names[:3])),
                               "\n".join(names))
            return None
        names = [fixes.constraint_text(sketch, n) for n in redundant]
        self._hud.add_text(translate("redundant: %s") % _escape(", ".join(names[:3])), "\n".join(names))
        return (translate("Remove redundant"), lambda s=sketch: fixes.remove_redundant(s),
                translate("Removes the constraints the sketch already has in other form"))

    def _reference_fix(self, problem):
        missing = fixes.missing_references(problem.obj)
        if not missing:
            return None
        prop, linked, element = missing[0]
        self._hud.add_separator()
        text = translate("%s of %s no longer exists") % (_element_text(element), _escape(linked.Label))
        if len(missing) > 1:
            text += " " + translate("(+%d more)") % (len(missing) - 1)
        self._hud.add_text(text, "\n".join("%s: %s, %s" % (p, o.Label, _element_text(e)) for p, o, e in missing))
        return (translate("Choose new reference"), lambda o=problem.obj, p=prop: _choose_reference(o, p),
                translate("Opens the feature to pick the edge or face again"))

    def _cells_fix(self, problem):
        errors = fixes.cell_errors(problem.obj)
        if not errors:
            return None
        self._hud.add_separator()
        cell, reason = errors[0]
        text = "%s: %s" % (cell, _escape(reason))
        if len(errors) > 1:
            text += " " + translate("(+%d more)") % (len(errors) - 1)
        self._hud.add_text(text, "\n".join("%s: %s" % e for e in errors))
        suggestion, corrected = fixes.cell_fix(problem.obj, cell, reason)
        if corrected:
            return (translate("Use %s") % suggestion,
                    lambda o=problem.obj, c=cell, f=corrected: fixes.set_cell(o, c, f),
                    translate("%s becomes: %s") % (cell, corrected))
        return (translate("Go to %s") % cell, lambda o=problem.obj, c=cell: _go_to_cell(o, c),
                translate("Opens the spreadsheet at this cell"))

    def _compound_fix(self, problem):
        body = fixes.body_of(problem.obj)
        if body is None:
            return None
        return (translate("Allow several solids"), lambda b=body: fixes.allow_compound(b),
                translate("Lets %s hold separate solids (Allow Compound)") % body.Label)

    def _file_fix(self, problem):
        found = fixes.missing_file(problem.message)
        if found is None:
            return None
        name, file_name = found
        self._hud.add_separator()
        self._hud.add_text(translate("“%s” not found") % _escape(file_name),
                           translate("Links to %s in %s") % (name, file_name))
        if "LinkedObject" not in problem.obj.PropertiesList:
            return None
        return (translate("Find file…"), lambda o=problem.obj, n=name, f=file_name: _find_file(o, n, f),
                translate("Pick the moved or renamed file; the link keeps pointing at %s") % name)

    def _input_fix(self, problem):
        empty = fixes.empty_inputs(problem.obj)
        if empty:
            self._hud.add_separator()
            self._hud.add_text(translate("%s is empty") % ", ".join(empty))
        return None

    def _step(self, delta: int) -> None:
        if self._shown:
            self._index = (self._index + delta) % len(self._shown)
            self._refresh()

    def _dismiss(self) -> None:
        self._notices = []
        self._dismissed = frozenset(p.key for p in self._shown if not isinstance(p, problems.Notice))
        self._hud.hide()
        self._markers.clear()

    # Actions -----------------------------------------------------------------------------

    def _run(self, action: str, obj) -> None:
        try:
            if action == problems.SHOW:
                _show(obj)
                return
            target = problems.sketch_of(obj) if action == problems.EDIT_SKETCH else obj
            Gui.Selection.clearSelection()
            Gui.getDocument(target.Document.Name).setEdit(target.Name)
            if action == problems.EDIT_SKETCH:
                conflicting, redundant = fixes.bad_constraints(target)
                if conflicting or redundant:
                    # Selected in the open sketch, so they are easy to find.
                    QtCore.QTimer.singleShot(0, lambda: _select_constraints(target, conflicting or redundant))
        except Exception as exc:
            App.Console.PrintWarning("Nyro UI: %s failed for %s: %s\n" % (action, obj.Name, exc))


def _notification_ms() -> int:
    """How long FreeCAD would have shown its popup (its own setting, seconds)."""
    params = App.ParamGet("User parameter:BaseApp/Preferences/NotificationArea")
    return max(3, params.GetInt("NotificationTime", NOTIFICATION_S)) * 1000


def _label(obj) -> str:
    try:
        return obj.Label if obj is not None else ""
    except Exception:
        return ""  # deleted meanwhile


def _about_edit(notice, editing) -> bool:
    """A task dialog that cannot apply its values reports it without object
    ("The feature could not be created …", "Extrusion: …"): while the feature
    in edit has a recompute error, the pill already says what is wrong."""
    if editing is None or (notice.obj is not None and not _same(notice.obj, editing)):
        return False
    try:
        return "Invalid" in editing.State
    except Exception:
        return False


def _same(a, b) -> bool:
    """FreeCAD hands out a new Python wrapper for each access: compare by name."""
    try:
        return a.Document is b.Document and a.Name == b.Name
    except Exception:
        return False


def _document(obj):
    try:
        return obj.Document
    except Exception:
        return None


def _undo(doc) -> None:
    doc.undo()
    doc.recompute()


def _select_constraints(sketch, numbers: list) -> None:
    for number in numbers:
        Gui.Selection.addSelection(sketch.Document.Name, sketch.Name, "Constraint%d" % number)


def _choose_reference(obj, prop: str) -> None:
    """Attachment: the attachment editor; otherwise the feature's own task panel."""
    Gui.Selection.clearSelection()
    try:
        if prop == "AttachmentSupport":
            Gui.Selection.addSelection(obj.Document.Name, obj.Name)
            Gui.runCommand("Part_EditAttachment")
        else:
            Gui.getDocument(obj.Document.Name).setEdit(obj.Name)
    except Exception as exc:
        App.Console.PrintWarning("Nyro UI: cannot open %s: %s\n" % (obj.Name, exc))


def _go_to_cell(sheet, cell: str) -> None:
    try:
        Gui.getDocument(sheet.Document.Name).setEdit(sheet.Name)
        view = Gui.getDocument(sheet.Document.Name).ActiveView
        if hasattr(view, "setCurrentIndex"):
            view.setCurrentIndex(cell)
    except Exception as exc:
        App.Console.PrintWarning("Nyro UI: cannot open %s at %s: %s\n" % (sheet.Name, cell, exc))


def _find_file(obj, name: str, file_name: str) -> None:
    import os

    from PySide import QtWidgets

    folder = os.path.dirname(obj.Document.FileName or "")
    path, _filter = QtWidgets.QFileDialog.getOpenFileName(
        mainwindow.main_window(), translate("Where is “%s”?") % file_name, folder,
        translate("FreeCAD documents") + " (*.FCStd)")
    if not path:
        return
    try:
        if not fixes.relink(obj, path, name):
            QtWidgets.QMessageBox.information(mainwindow.main_window(), "Nyro UI",
                                              translate("%s contains no object %s.") % (os.path.basename(path), name))
    except Exception as exc:
        App.Console.PrintWarning("Nyro UI: cannot link %s to %s: %s\n" % (obj.Name, path, exc))


def _show(obj) -> None:
    """Selects the object; the model tree scrolls to it and opens its parents."""
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj.Document.Name, obj.Name)


_ELEMENT_KINDS = {
    "Edge": QT_TRANSLATE_NOOP("NyroUI", "Edge %s"),
    "Face": QT_TRANSLATE_NOOP("NyroUI", "Face %s"),
    "Vertex": QT_TRANSLATE_NOOP("NyroUI", "Vertex %s"),
}


def _element_text(element: str) -> str:
    """'?Edge14' -> 'Edge 14'. FreeCAD marks an element it can no longer find with '?'."""
    name = element.lstrip("?")
    match = re.fullmatch(r"(Edge|Face|Vertex)(\d+)", name)
    return translate(_ELEMENT_KINDS[match.group(1)]) % match.group(2) if match else name


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
