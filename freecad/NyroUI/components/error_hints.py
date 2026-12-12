# SPDX-License-Identifier: MIT
"""Understandable recompute errors: a pill at the top of the 3D view names
the object that failed, says why in plain words and offers the action that
usually fixes it (edit the sketch, edit the feature, show it).

Only causes are listed; objects that fail because of them are counted as
follow-up errors. With several causes the pill steps through them. It
disappears when the next recompute is clean; × hides it until a different
problem turns up. Hidden while something is in edit and while the active
tab is not a 3D view.

Where core/fixes.py knows more, the pill says it and offers the fix: the
largest size a failed fillet or chamfer can have (searched once per problem,
after the pill is shown), or the open ends of a sketch, marked in the 3D view,
with a button that closes the gaps; for a formula with an unknown name the
property, the name and the closest existing one, with a button that corrects
it; for a pad or pocket that changes nothing, a button that tries the other
direction.
"""

import FreeCAD as App
import FreeCADGui as Gui

from PySide import QtCore

from ..core import context, fixes, mainwindow, palette, problems
from ..core.i18n import translate
from .hud import TOP, Hud, error_color
from .view_markers import Markers

WARNING = "⚠"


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

    def activate(self) -> None:
        from ..core import settings

        if not settings.error_hints_enabled():
            return
        self._hud = Hud(TOP, tone="error")
        self._watcher = problems.Watcher(self._refresh)
        self._edit_observer = _EditObserver(self._refresh)
        Gui.addDocumentObserver(self._edit_observer)
        self._view_connection = mainwindow.connect_view_activated(lambda *_a: self._refresh())
        self._refresh()

    def deactivate(self) -> None:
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
            self._hud.stop()
            self._hud = None

    # Content -----------------------------------------------------------------------------

    def _current_problems(self) -> list:
        doc = App.ActiveDocument
        return problems.report().for_document(doc) if doc is not None else []

    def _refresh(self) -> None:
        if self._hud is None:
            return
        found = self._current_problems()
        keys = frozenset(p.key for p in found)
        if keys != self._dismissed:
            self._dismissed = frozenset()  # a different problem: show again
        if [p.key for p in found] != [p.key for p in self._shown]:
            self._index = 0
        self._shown = found
        view = mainwindow.active_3d_view()
        if not found or self._dismissed or view is None or context.edit_object() is not None:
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
        hud.add_text("<b>%s</b>: %s" % (_escape(problem.obj.Label), _escape(text)), tooltip)
        self._markers.clear()
        fix = None  # (button text, callback, tooltip)
        if problem.kind == problems.ROUNDING_TOO_LARGE:
            fix = self._rounding_fix(problem)
        elif problem.kind == problems.OPEN_SKETCH:
            fix = self._open_sketch_fix(problem)
        elif problem.kind == problems.FORMULA:
            fix = self._formula_fix(problem)
        elif problem.kind == problems.NO_EFFECT:
            fix = self._direction_fix(problem)
        if problem.follow_ups:
            hud.add_separator()
            label = hud.add_text(translate("%d follow-up errors") % len(problem.follow_ups)
                                 if len(problem.follow_ups) != 1 else translate("1 follow-up error"))
            label.setObjectName("NyroUIHudLabel")
            label.setToolTip(translate("Fail only because of this one:") + "\n" + "\n".join(problem.follow_ups))
        if fix is not None:
            hud.add_button(fix[0], fix[1], fix[2], primary=True)
        for i, action in enumerate(problem.actions):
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
        return (translate("Use %s") % text, lambda o=problem.obj, s=size: fixes.set_rounding(o, s),
                translate("Sets the largest size that works for these edges"))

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

    def _step(self, delta: int) -> None:
        if self._shown:
            self._index = (self._index + delta) % len(self._shown)
            self._refresh()

    def _dismiss(self) -> None:
        self._dismissed = frozenset(p.key for p in self._shown)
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
        except Exception as exc:
            App.Console.PrintWarning("Nyro UI: %s failed for %s: %s\n" % (action, obj.Name, exc))


def _show(obj) -> None:
    """Selects the object; the model tree scrolls to it and opens its parents."""
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj.Document.Name, obj.Name)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
