# SPDX-License-Identifier: MIT
"""What a Part Design feature does to its body, as shapes to draw.

For a feature: the material it added and the material it removed, computed
from the body before (BaseFeature) and after it with two booleans; for the
first feature of a body, its whole shape. This works for every kind of
feature (pads, pockets, patterns, fillets) and changes nothing in the
document. FreeCAD's own PreviewShape is not used: updating it marks the
document modified, and for patterns it holds only the original.
For a sketch or a datum: its own geometry.

Results are cached per object until it is recomputed (forget()). A boolean
that fails, or took too long once, is replaced by the feature's tool shape
(AddSubShape) for that object from then on.
No widgets here; components/feature_preview.py draws the result.
"""

import time

import FreeCAD as App

ADD, REMOVE, GEOMETRY = "add", "remove", "geometry"
SLOW_SECONDS = 0.5
MIN_VOLUME = 1e-6  # mm³; less is numerical noise of the booleans
_SUBTRACTIVE = ("Pocket", "Hole", "Groove", "Subtractive")

_cache = {}  # (document name, object name) -> list of (shape in body coordinates, role)
_slow = set()  # keys whose boolean was too slow or failed


def owner(obj):
    """The Part Design body obj lies in, or None."""
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    if parent is not None and parent.isDerivedFrom("PartDesign::Body"):
        return parent
    return None


def is_feature(obj) -> bool:
    return obj.isDerivedFrom("PartDesign::Feature") and not obj.isDerivedFrom("PartDesign::Body")


def is_previewable(obj) -> bool:
    """Features, sketches and datums inside a Part Design body."""
    if obj is None or owner(obj) is None:
        return False
    return (is_feature(obj) or obj.isDerivedFrom("Sketcher::SketchObject")
            or obj.isDerivedFrom("Part::Datum") or obj.TypeId.startswith("PartDesign::Datum")
            or obj.TypeId == "PartDesign::ShapeBinder")


def effect(obj) -> list:
    """(shape in global coordinates, role) pairs; empty if there is nothing to show."""
    key = (obj.Document.Name, obj.Name)
    if key not in _cache:
        _cache[key] = _compute(obj, key)
    # Placed now, not cached: moving the body recomputes none of its features.
    return _globalised(obj, _cache[key])


def changes_nothing(obj) -> bool:
    """True for a valid feature whose body is the same before and after it."""
    if not is_feature(obj) or not _usable(obj.Shape) or "Invalid" in obj.State:
        return False
    base = getattr(obj, "BaseFeature", None)
    return base is not None and _usable(base.Shape) and not effect(obj)


def forget(obj=None) -> None:
    """Drops cached results: of one object (after its recompute), or all.
    A slow object stays slow: its next result is the tool shape."""
    if obj is None:
        _cache.clear()
        _slow.clear()
        return
    _cache.pop((obj.Document.Name, obj.Name), None)


def forget_document(name: str) -> None:
    for key in [k for k in _cache if k[0] == name]:
        _cache.pop(key, None)
    for key in [k for k in _slow if k[0] == name]:
        _slow.discard(key)


def _compute(obj, key) -> list:
    if not is_feature(obj):
        shape = getattr(obj, "Shape", None)
        return [(shape, GEOMETRY)] if _usable(shape) else []
    result = obj.Shape
    base = getattr(obj, "BaseFeature", None)
    before = base.Shape if base is not None else None
    if not _usable(result):
        return []
    if not _usable(before):
        return [(result, ADD)]
    if key not in _slow:
        start = time.perf_counter()
        try:
            removed = before.cut(result)
            added = result.cut(before)
        except Exception as exc:  # OCC errors: fall back to the tool shape
            App.Console.PrintLog("Nyro UI: feature preview of %s: %s\n" % (obj.Label, exc))
            _slow.add(key)
        else:
            if time.perf_counter() - start > SLOW_SECONDS:
                _slow.add(key)  # this one is cached; after a recompute the tool shape is used
            # Empty: the feature changes nothing (suppressed, cuts only air, ...).
            return [(s, role) for s, role in ((added, ADD), (removed, REMOVE)) if _has_volume(s)]
    return _tool(obj)


def _tool(obj) -> list:
    tool = getattr(obj, "AddSubShape", None)
    if not _usable(tool):
        return []
    tool = tool.copy()
    tool.Placement = obj.Placement.multiply(tool.Placement)  # AddSubShape is in the feature's coordinates
    role = REMOVE if any(s in obj.TypeId for s in _SUBTRACTIVE) else ADD
    return [(tool, role)]


def _globalised(obj, items: list) -> list:
    """Feature shapes are in body coordinates; the body may be placed."""
    body = owner(obj)
    if body is None:
        return items
    placement = body.getGlobalPlacement()
    moved = []
    for shape, role in items:
        shape = shape.copy()
        shape.Placement = placement.multiply(shape.Placement)
        moved.append((shape, role))
    return moved


def _usable(shape) -> bool:
    return shape is not None and not shape.isNull()


def _has_volume(shape) -> bool:
    try:
        return _usable(shape) and bool(shape.Solids) and shape.Volume > MIN_VOLUME
    except Exception:
        return False
