# SPDX-License-Identifier: MIT
"""Where a ring sits in the editor's tree, which ring really opens for a row, and
where a new ring goes in the layout. No Qt, no editing state.

Tree: scope ("" = every workbench, else a workbench) › situation › special case.
A ring's situation follows from its conditions (situation()); the first ring of
a scope and situation without extra conditions is the situation's own ring,
the others are its special cases. What a row shows as opening comes from
RingLayout.context_for on a sample of that situation, never from rules of its own,
so the editor cannot tell anything the ring menu does not do.
"""

from ..components.ringmenu import model
from ..core.context import Situation
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from . import ring_conditions as rc

# The situations every scope shows, in this order.
FIXED = ("none", "face", "edge", "vertex", "object")
ANY = "any"        # something selected, of any kind (e.g. Assembly)
ALWAYS = "always"  # no selection condition at all (the last fallback)
EDIT = "edit:"     # prefix, followed by the edited type
LABELS = {
    "none": QT_TRANSLATE_NOOP("NyroUI", "Nothing selected"),
    "face": QT_TRANSLATE_NOOP("NyroUI", "Face selected"),
    "edge": QT_TRANSLATE_NOOP("NyroUI", "Edge selected"),
    "vertex": QT_TRANSLATE_NOOP("NyroUI", "Vertex selected"),
    "object": QT_TRANSLATE_NOOP("NyroUI", "Object selected"),
    ANY: QT_TRANSLATE_NOOP("NyroUI", "Any selection"),
    ALWAYS: QT_TRANSLATE_NOOP("NyroUI", "Always"),
}
WITNESS_WORKBENCH = "\0none"  # a workbench no ring names: shows what the global rings do


def situation(ring: model.RingContext) -> str:
    if ring.edit_types:
        return EDIT + ring.edit_types[0]
    if ring.selection is not None:
        return ring.selection
    if ring.max_count == 0:
        return "none"
    if ring.object_types or (ring.min_count is not None and ring.min_count >= 1):
        return ANY
    return ALWAYS


def is_plain(ring: model.RingContext) -> bool:
    """No conditions beyond its scope and situation."""
    key = situation(ring)
    if ring.object_types or ring.active_body is not None:
        return False
    if key == "none":
        return ring.min_count in (None, 0) and ring.max_count in (None, 0)
    if key == ANY:
        return ring.min_count in (None, 1) and ring.max_count is None
    return ring.min_count is None and ring.max_count is None


def scopes_of(ring: model.RingContext) -> list:
    return list(ring.workbenches) or [""]


def rings(layout: model.RingLayout, scope: str, key: str) -> list:
    """Rings of scope and situation, in file order (= the order they are checked)."""
    return [r for r in layout.contexts if scope in scopes_of(r) and situation(r) == key]


def own_ring(layout, scope: str, key: str):
    """The situation's own ring: the first one without extra conditions."""
    return next((r for r in rings(layout, scope, key) if is_plain(r)), None)


def special_cases(layout, scope: str, key: str) -> list:
    own = own_ring(layout, scope, key)
    return [r for r in rings(layout, scope, key) if r is not own]


def keys(layout, scope: str) -> list:
    """Situations shown under scope: its edit situations, the fixed ones, then its catch-alls."""
    present = {situation(r) for r in layout.contexts if scope in scopes_of(r)}
    edits = sorted(k for k in present if k.startswith(EDIT))
    return edits + list(FIXED) + [k for k in (ANY, ALWAYS) if k in present]


def label(key: str) -> str:
    if key == EDIT + rc.SKETCH:
        return translate("Editing a sketch")
    if key.startswith(EDIT):
        return translate("Editing: %s") % rc.type_title(key[len(EDIT):])
    return translate(LABELS[key])


# What opens ---------------------------------------------------------------------------------

class _Sample:
    """A selected object of a type; derives like the real type if FreeCAD knows it."""

    def __init__(self, type_id: str):
        self.TypeId = type_id

    def isDerivedFrom(self, other: str) -> bool:  # noqa: N802 - FreeCAD API
        return derives(self.TypeId, other)


def derives(type_id: str, base: str) -> bool:
    if type_id == base:
        return True
    try:
        import FreeCAD as App
        found = App.Base.TypeId.fromName(type_id)
        return not found.isBad() and found.isDerivedFrom(base)
    except Exception:
        return False


def sample(scope: str, key: str, active_body: bool = False) -> Situation:
    """The situation a row stands for: one generic element of that kind selected."""
    workbench = scope or WITNESS_WORKBENCH
    if key.startswith(EDIT):
        return Situation(edit_type=key[len(EDIT):], workbench=workbench, active_body=active_body)
    if key in ("none", ALWAYS):
        return Situation(workbench=workbench, active_body=active_body)
    kind = "object" if key == ANY else key
    return Situation(workbench=workbench, selection=kind, count=1,
                     objects=[_Sample("App::DocumentObject")], active_body=active_body)


def witness(ring: model.RingContext, scope: str) -> Situation:
    """A situation that ring is meant for: built from its own conditions."""
    workbench = scope or WITNESS_WORKBENCH
    if ring.edit_types:
        return Situation(edit_type=ring.edit_types[0], workbench=workbench,
                         selection=ring.selection or "none", active_body=bool(ring.active_body))
    key = situation(ring)
    if key == "none" or (key == ALWAYS and not ring.object_types):
        return Situation(workbench=workbench, active_body=bool(ring.active_body))
    count = ring.min_count if ring.min_count else (ring.max_count if ring.max_count else 1)
    type_id = ring.object_types[0] if ring.object_types else "App::DocumentObject"
    kind = ring.selection if ring.selection not in (None, "none") else "object"
    return Situation(workbench=workbench, selection=kind, count=count,
                     objects=[_Sample(type_id)] * max(count, 1), active_body=bool(ring.active_body))


def opens(layout, scope: str, key: str, automatic=()):
    return layout.context_for(sample(scope, key), automatic)


def winner(layout, ring, scope: str):
    """The ring that opens in the situation ring is meant for (ring itself if it opens)."""
    return layout.context_for(witness(ring, scope))


# Where a new ring goes ----------------------------------------------------------------------

def covers(wide, narrow) -> bool:
    """True if wide matches every situation narrow matches (same scope and situation)."""
    if wide.object_types:
        if not narrow.object_types:
            return False
        if not all(any(derives(t, w) for w in wide.object_types) for t in narrow.object_types):
            return False
    if wide.min_count is not None and (narrow.min_count or 0) < wide.min_count:
        return False
    if wide.max_count is not None and (narrow.max_count is None or narrow.max_count > wide.max_count):
        return False
    return wide.active_body is None or wide.active_body == narrow.active_body


def insert_position(layout, ring, scope: str) -> int:
    """Index in layout.contexts for a new ring of scope:
    - before the first ring of its situation that covers it (special cases before
      broader rings and the own ring);
    - else after the other rings of its situation;
    - else before the scope's catch-alls; else after the scope's last ring."""
    contexts = layout.contexts
    key = situation(ring)
    same = rings(layout, scope, key)
    for other in same:
        if covers(other, ring):
            return contexts.index(other)
    if same:
        return contexts.index(same[-1]) + 1
    catch_all = [r for r in contexts if scope in scopes_of(r) and situation(r) in (ANY, ALWAYS)
                 and not r.edit_types]
    if catch_all and not key.startswith(EDIT):
        return contexts.index(catch_all[0])
    of_scope = [r for r in contexts if scope in scopes_of(r)]
    return contexts.index(of_scope[-1]) + 1 if of_scope else len(contexts)
