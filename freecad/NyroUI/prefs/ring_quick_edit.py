# SPDX-License-Identifier: MIT
"""Quick edits from the open ring menu (right click on a button or a free
place): change or remove a command, add one on a free place.

The change goes to the ring that opened. An automatic ring (made from a
workbench's toolbars) is not stored; the workbench's automatic rings first
become own rings, as in the ring editor, so the others stay as they were.
A command may appear in a ring more than once.

Items are addressed by path (index in the ring, index in its fan or None),
because the change is made on a freshly loaded copy of the layout.
"""

from ..components.ringmenu import component as ringmenu_component
from ..components.ringmenu import model
from .ring_catalog import Catalog, materialize


def item_at(ring, path: tuple):
    index, child = path
    item = ring.items[index]
    return item if child is None else item.items[child]


def replace(ring, path: tuple, command_id: str) -> None:
    item = item_at(ring, path)
    item.command = command_id
    item.title, item.icon, item.items = "", "", []


def remove(ring, path: tuple) -> None:
    index, child = path
    if child is None:
        del ring.items[index]
        return
    submenu = ring.items[index]
    del submenu.items[child]
    if not submenu.items:
        del ring.items[index]  # an empty fan is no button


def add(ring, slot: int, command_id: str) -> None:
    ring.items.append(model.RingItem(command=command_id, slot=slot))
    ring.items.sort(key=lambda i: i.slot)


def apply(ring_id: str, now, automatic: list, change) -> model.RingLayout:
    """Loads the stored layout, applies change(ring) to the ring that opened
    and saves. Returns the saved layout."""
    store = ringmenu_component.store()
    layout = model.parse(store.load())
    ring = next((r for r in layout.contexts if r.id == ring_id), None)
    if ring is None:  # an automatic ring
        materialize(layout, now.workbench, automatic)
        ring = layout.context_for(now)
    change(ring)
    data = model.to_dict(layout)
    model.validate(data)
    store.save(data)
    return layout


def catalog(ring, workbench: str) -> list:
    """(group title, [command ids]) that fit ring, for the command popover."""
    commands = Catalog([workbench] if workbench else [])
    return commands.groups(ring, commands.allowed(ring))
