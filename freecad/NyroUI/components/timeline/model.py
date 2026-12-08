# SPDX-License-Identifier: MIT
"""Timeline entries of a PartDesign body. Reads FreeCAD objects, no Qt.

The order is the body's own history order (Body.Group). Everything after the
body's Tip is rolled back. Only PartDesign features can become the Tip.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    name: str
    label: str
    type_id: str
    can_be_tip: bool
    rolled_back: bool
    invalid: bool
    suppressed: bool


def entries(body) -> list:
    if body is None:
        return []
    tip = getattr(body, "Tip", None)
    tip_name = tip.Name if tip is not None else ""
    result = []
    after_tip = tip is None
    for obj in body.Group:
        if obj.isDerivedFrom("App::Origin"):
            continue
        result.append(Entry(
            name=obj.Name,
            label=obj.Label,
            type_id=obj.TypeId,
            can_be_tip=obj.isDerivedFrom("PartDesign::Feature"),
            rolled_back=after_tip,
            invalid="Invalid" in obj.State or "Error" in obj.State,
            suppressed=bool(getattr(obj, "Suppressed", False)),
        ))
        if obj.Name == tip_name:
            after_tip = True
    return result


def tip_index(items: list) -> int:
    """Index of the last entry that is not rolled back, -1 if all are."""
    index = -1
    for n, item in enumerate(items):
        if not item.rolled_back:
            index = n
    return index


def tip_for_boundary(items: list, boundary: int):
    """Feature to make Tip when the marker is dropped after items[boundary - 1].

    Searches backwards for an entry that can be the Tip; None if there is none.
    """
    for index in range(min(boundary, len(items)) - 1, -1, -1):
        if items[index].can_be_tip:
            return items[index].name
    return None
