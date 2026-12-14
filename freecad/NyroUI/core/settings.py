# SPDX-License-Identifier: MIT
"""User settings stored in FreeCAD's parameter store.

Settings are scalar options (on/off, sizes, shortcuts). Layout data such as
the ribbon content lives in JSON files managed by core.config.
"""

import FreeCAD as App

from ..command_ids import OPTIONAL_COMMANDS

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/NyroUI"

BUTTON_SIZES = ("large", "medium", "small")


def _group():
    return App.ParamGet(PARAM_PATH)


def _get_bool(name: str, default: bool) -> bool:
    return _group().GetBool(name, default)


def _set_bool(name: str, value: bool) -> None:
    _group().SetBool(name, bool(value))


def _get_str(name: str, default: str) -> str:
    return _group().GetString(name, default)


def _set_str(name: str, value: str) -> None:
    _group().SetString(name, value)


def is_enabled() -> bool:
    """True if the Nyro UI UI was active when FreeCAD was last used."""
    return _get_bool("Enabled", False)


def set_enabled(value: bool) -> None:
    _set_bool("Enabled", value)


def overlay_enabled() -> bool:
    return _get_bool("Overlay", True)


def set_overlay_enabled(value: bool) -> None:
    _set_bool("Overlay", value)


def button_size() -> str:
    size = _get_str("ButtonSize", "medium")
    return size if size in BUTTON_SIZES else "medium"


def set_button_size(value: str) -> None:
    if value in BUTTON_SIZES:
        _set_str("ButtonSize", value)


def show_labels() -> bool:
    return _get_bool("ShowLabels", True)


def set_show_labels(value: bool) -> None:
    _set_bool("ShowLabels", value)


def show_unpinned() -> bool:
    """Also show the unpinned commands of a group when there is room. Off by
    default: groups show only their pinned commands, the rest is in the menu
    behind the group title."""
    return _get_bool("ShowUnpinned", False)


def set_show_unpinned(value: bool) -> None:
    _set_bool("ShowUnpinned", value)


def auto_hide() -> bool:
    return _get_bool("AutoHide", False)


def set_auto_hide(value: bool) -> None:
    _set_bool("AutoHide", value)



RING_MOUSE_BUTTONS = ("none", "back", "forward")


def ring_mouse_button() -> str:
    """Side mouse button that opens the ring menu: none, back or forward."""
    value = _get_str("RingMouseButton", "none")
    return value if value in RING_MOUSE_BUTTONS else "none"


def set_ring_mouse_button(value: str) -> None:
    if value in RING_MOUSE_BUTTONS:
        _set_str("RingMouseButton", value)


THEMES = ("off", "auto", "dark", "light")


def theme() -> str:
    """Nyro UI theme: off (keep FreeCAD's), auto (follow FreeCAD's brightness), dark, light."""
    value = _get_str("Theme", "auto")
    return value if value in THEMES else "auto"


def set_theme(value: str) -> None:
    if value in THEMES:
        _set_str("Theme", value)


def tree_style_enabled() -> bool:
    return _get_bool("TreeStyle", True)


def set_tree_style_enabled(value: bool) -> None:
    _set_bool("TreeStyle", value)


def tree_search_enabled() -> bool:
    """Search field above the model tree (needs the framed tree items)."""
    return _get_bool("TreeSearch", False)


def set_tree_search_enabled(value: bool) -> None:
    _set_bool("TreeSearch", value)


def selection_info_enabled() -> bool:
    """Measures of the selected geometry at the bottom of the 3D view."""
    return _get_bool("SelectionInfo", True)


def set_selection_info_enabled(value: bool) -> None:
    _set_bool("SelectionInfo", value)


def error_hints_enabled() -> bool:
    """Recompute errors explained over the 3D view and marked in the model tree."""
    return _get_bool("ErrorHints", True)


def set_error_hints_enabled(value: bool) -> None:
    _set_bool("ErrorHints", value)


def parameter_card_enabled() -> bool:
    """Page "Parameters" in the card on the right (overlay only)."""
    return _get_bool("ParameterCard", True)


def set_parameter_card_enabled(value: bool) -> None:
    _set_bool("ParameterCard", value)


def feature_preview_enabled() -> bool:
    return _get_bool("FeaturePreview", True)


def set_feature_preview_enabled(value: bool) -> None:
    _set_bool("FeaturePreview", value)


def shortcut_help_shown() -> bool:
    """True once the shortcut panel was shown on first activation."""
    return _get_bool("ShortcutHelpShown", False)


def set_shortcut_help_shown(value: bool) -> None:
    _set_bool("ShortcutHelpShown", value)


# Width of the card on the right (overlay area incl. its margin), set by dragging its edge.
CARD_WIDTH_DEFAULT = 320
CARD_WIDTH_MIN = 240
CARD_WIDTH_MAX = 720


def card_width() -> int:
    width = _group().GetInt("CardWidth", CARD_WIDTH_DEFAULT)
    return max(CARD_WIDTH_MIN, min(CARD_WIDTH_MAX, width))


def set_card_width(value: int) -> None:
    _group().SetInt("CardWidth", max(CARD_WIDTH_MIN, min(CARD_WIDTH_MAX, int(value))))


def command_enabled(command_id: str) -> bool:
    """False for an optional command the user switched off."""
    name = OPTIONAL_COMMANDS.get(command_id)
    return name is None or _get_bool(name, True)


def set_command_enabled(command_id: str, value: bool) -> None:
    _set_bool(OPTIONAL_COMMANDS[command_id], value)


# Open in slicer ------------------------------------------------------------------------
# The slicer list, the last choice and the folder are machine-specific (program
# paths), so they are not part of the profile; the format is.

def slicers_json() -> str:
    """Configured slicers as JSON, empty if never set (then they are detected)."""
    return _get_str("Slicers", "")


def set_slicers_json(value: str) -> None:
    _set_str("Slicers", value)


def last_slicer() -> str:
    return _get_str("SlicerLast", "")


def set_last_slicer(value: str) -> None:
    _set_str("SlicerLast", value)


def slicer_format() -> str:
    return _get_str("SlicerFormat", "")


def set_slicer_format(value: str) -> None:
    _set_str("SlicerFormat", value)


def slicer_folder() -> str:
    """Folder for the files opened in the slicer, empty for the default."""
    return _get_str("SlicerFolder", "")


def set_slicer_folder(value: str) -> None:
    _set_str("SlicerFolder", value)


# Pin image ---------------------------------------------------------------------------
IMAGE_TRANSPARENCY_DEFAULT = 50


def image_transparency() -> int:
    """Transparency (0-100) an opaque image gets when it is pinned; the last one used."""
    return max(0, min(100, _group().GetInt("ImageTransparency", IMAGE_TRANSPARENCY_DEFAULT)))


def set_image_transparency(value: int) -> None:
    _group().SetInt("ImageTransparency", max(0, min(100, int(value))))


# Profile (export/import between computers) -----------------------------------------

# Options that describe how the user wants the interface. Not included: whether
# Nyro UI is on (Enabled) and one-time state such as ShortcutHelpShown.
PROFILE_OPTIONS = {
    "AutoHide": bool,
    "ErrorHints": bool,
    "FeaturePreview": bool,
    "ButtonSize": str,
    "Overlay": bool,
    "ParameterCard": bool,
    "PinImage": bool,
    "RingMouseButton": str,
    "SelectionInfo": bool,
    "SendToSlicer": bool,
    "ShowLabels": bool,
    "ShowUnpinned": bool,
    "SlicerFormat": str,
    "Theme": str,
    "TreeSearch": bool,
    "TreeStyle": bool,
}


def profile_values() -> dict:
    """The profile options the user has set (unset ones keep their default)."""
    group = _group()
    values = {}
    for name, kind in PROFILE_OPTIONS.items():
        if kind is bool and name in group.GetBools():
            values[name] = group.GetBool(name)
        elif kind is str and name in group.GetStrings():
            values[name] = group.GetString(name)
    return values


def validate_profile_values(values) -> dict:
    """Known options with the right type; anything else is dropped."""
    if not isinstance(values, dict):
        raise ValueError("settings must be an object")
    return {k: v for k, v in values.items() if k in PROFILE_OPTIONS and type(v) is PROFILE_OPTIONS[k]}


def set_profile_values(values: dict) -> None:
    """Replaces all profile options: given ones are set, the others reset."""
    reset_profile_values()
    for name, value in validate_profile_values(values).items():
        (_set_bool if PROFILE_OPTIONS[name] is bool else _set_str)(name, value)


def reset_profile_values() -> None:
    group = _group()
    for name, kind in PROFILE_OPTIONS.items():
        if kind is bool:
            group.RemBool(name)
        else:
            group.RemString(name)
