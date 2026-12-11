# SPDX-License-Identifier: MIT
"""The whole Nyro UI setup as one file: export, import and reset.

A profile holds the settings, the ribbon layout, the ring menus and the
shortcuts of the Nyro UI commands, so the same setup can be used on another
computer. Machine-specific state (window and panel sizes, on/off) is not part
of it. A layout section is null when the user kept the bundled default, so an
imported profile keeps following future updates of that default.
"""

import json

import FreeCADGui as Gui

from .. import command_ids as ids
from ..components.ribbon import component as ribbon_component
from ..components.ringmenu import component as ring_component
from ..core import commands, settings
from ..core.i18n import QT_TRANSLATE_NOOP

FORMAT = "nyroui-profile"
VERSION = 1
EXTENSION = "nyroui"

SECTIONS = (
    ("settings", QT_TRANSLATE_NOOP("NyroUI", "Settings")),
    ("ribbon", QT_TRANSLATE_NOOP("NyroUI", "Ribbon layout")),
    ("ringmenu", QT_TRANSLATE_NOOP("NyroUI", "Ring menus")),
    ("shortcuts", QT_TRANSLATE_NOOP("NyroUI", "Shortcuts")),
)


def _stores() -> dict:
    return {"ribbon": ribbon_component.store(), "ringmenu": ring_component.store()}


def _shortcut(command_id: str) -> str:
    command = Gui.Command.get(command_id)
    return command.getShortcut() if command else ""


def export_to(path: str) -> None:
    data = {"format": FORMAT, "version": VERSION, "settings": settings.profile_values()}
    for section, store in _stores().items():
        data[section] = store.load() if store.has_user_changes() else None
    data["shortcuts"] = {command_id: _shortcut(command_id) for command_id in ids.DEFAULT_SHORTCUTS}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def read(path: str) -> dict:
    """The valid sections of a profile file. Raises OSError/ValueError."""
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError:
            data = None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("not a Nyro UI profile")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise ValueError("profile version %r is not supported" % data.get("version"))
    profile = {}
    if "settings" in data:
        profile["settings"] = settings.validate_profile_values(data["settings"])
    for section, store in _stores().items():
        if section in data:
            profile[section] = None if data[section] is None else store.validate(data[section])
    if "shortcuts" in data:
        shortcuts = data["shortcuts"]
        if not isinstance(shortcuts, dict):
            raise ValueError("shortcuts must be an object")
        profile["shortcuts"] = {k: v for k, v in shortcuts.items()
                                if k in ids.DEFAULT_SHORTCUTS and isinstance(v, str)}
    return profile


def apply(profile: dict, sections) -> list:
    """Applies the chosen sections of a profile read(). Returns the shortcuts
    that were skipped because their keys are used by another command."""
    if "settings" in sections and "settings" in profile:
        settings.set_profile_values(profile["settings"])
    for section, store in _stores().items():
        if section in sections and section in profile:
            if profile[section] is None:
                store.reset()
            else:
                store.save(profile[section])
    skipped = []
    if "shortcuts" in sections:
        for command_id, text in profile.get("shortcuts", {}).items():
            if not _set_shortcut(command_id, text):
                skipped.append(text)
    return skipped


def reset_all() -> None:
    """Default settings, layouts and shortcuts. Nyro UI stays on or off."""
    settings.reset_profile_values()
    for store in _stores().values():
        store.reset()
    for command_id, text in ids.DEFAULT_SHORTCUTS.items():
        _set_shortcut(command_id, text)


def _set_shortcut(command_id: str, text: str) -> bool:
    command = Gui.Command.get(command_id)
    if command is None:
        return True
    if commands.shortcut_conflicts(text, ignore=command_id):
        return False
    if text != command.getShortcut():
        command.setShortcut(text)
    return True
