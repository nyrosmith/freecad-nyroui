# SPDX-License-Identifier: MIT
"""Understandable recompute errors: a pill at the top of the 3D view names
the object that failed, says why in plain words and offers the action that
usually fixes it (edit the sketch, edit the feature, show it).

Only causes are listed; objects that fail because of them are counted as
follow-up errors. With several causes the pill steps through them. It
disappears when the next recompute is clean; × hides it until a different
problem turns up. Hidden while something is in edit and while the active
tab is not a 3D view.
"""

import FreeCAD as App
import FreeCADGui as Gui

from ..core import context, mainwindow, problems
from ..core.i18n import translate
from .hud import TOP, Hud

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
            return
        self._index = min(self._index, len(found) - 1)
        self._build(found[self._index], len(found))
        self._hud.show_over(view)

    def _build(self, problem, count: int) -> None:
        hud = self._hud
        hud.clear()
        hud.add_icon(WARNING)
        tooltip = "%s\n\nFreeCAD: %s" % (problem.text, problem.message.strip())
        hud.add_text("<b>%s</b>: %s" % (_escape(problem.obj.Label), _escape(problem.text)), tooltip)
        if problem.follow_ups:
            hud.add_separator()
            label = hud.add_text(translate("%d follow-up errors") % len(problem.follow_ups)
                                 if len(problem.follow_ups) != 1 else translate("1 follow-up error"))
            label.setObjectName("NyroUIHudLabel")
            label.setToolTip(translate("Fail only because of this one:") + "\n" + "\n".join(problem.follow_ups))
        for i, action in enumerate(problem.actions):
            hud.add_button(translate(problems.ACTION_LABELS[action]),
                           lambda a=action, o=problem.obj: self._run(a, o), primary=i == 0)
        if count > 1:
            hud.add_button("‹", lambda: self._step(-1), translate("Previous problem"))
            hud.add_label("%d/%d" % (self._index + 1, count))
            hud.add_button("›", lambda: self._step(1), translate("Next problem"))
        hud.add_close(self._dismiss)

    def _step(self, delta: int) -> None:
        if self._shown:
            self._index = (self._index + delta) % len(self._shown)
            self._refresh()

    def _dismiss(self) -> None:
        self._dismissed = frozenset(p.key for p in self._shown)
        self._hud.hide()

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
