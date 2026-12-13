# SPDX-License-Identifier: MIT
"""Reversible changes to FreeCAD parameters.

A ParamChanges object records the original value (or absence) of every
parameter before it is changed and can restore all of them exactly.
"""

import FreeCAD as App

_SETTERS = {"Boolean": "SetBool", "Integer": "SetInt", "Unsigned": "SetUnsigned",
            "Float": "SetFloat", "String": "SetString"}
_REMOVERS = {"Boolean": "RemBool", "Integer": "RemInt", "Unsigned": "RemUnsigned",
             "Float": "RemFloat", "String": "RemString"}


# GetContents() reports some types with longer names than the setters use.
_CONTENT_KINDS = {"Unsigned Long": "Unsigned"}


def _current(group, kind: str, name: str):
    for entry_kind, entry_name, value in group.GetContents() or []:
        if _CONTENT_KINDS.get(entry_kind, entry_kind) == kind and entry_name == name:
            return value
    return None


class GroupSnapshot:
    """The booleans of one parameter group, to put back after FreeCAD itself
    wrote to the group (e.g. toolbar visibility saved on a workbench switch)."""

    def __init__(self, path: str):
        self._path = path
        self._values = None

    def take(self) -> None:
        self._values = {name: value for kind, name, value in App.ParamGet(self._path).GetContents() or []
                        if kind == "Boolean"}

    def restore(self) -> None:
        if self._values is None:
            return
        group = App.ParamGet(self._path)
        for kind, name, value in group.GetContents() or []:
            if kind == "Boolean" and name not in self._values:
                group.RemBool(name)
        for name, value in self._values.items():
            if _current(group, "Boolean", name) != value:
                group.SetBool(name, value)
        self._values = None


class ParamChanges:
    def __init__(self, absent_defaults: dict = None):
        """absent_defaults: {(path, kind, name): value} for parameters that must
        be restored to a value instead of being removed when they were absent."""
        self._original = {}  # (path, kind, name) -> value or None (absent)
        self._order = []
        self._absent_defaults = absent_defaults or {}

    def set(self, path: str, kind: str, name: str, value) -> None:
        group = App.ParamGet(path)
        key = (path, kind, name)
        if key not in self._original:
            self._original[key] = _current(group, kind, name)
            self._order.append(key)
        getattr(group, _SETTERS[kind])(name, value)

    def restore(self) -> None:
        # Same order as the changes were made: parameters that trigger a reload
        # in FreeCAD (set last on purpose) are also restored last.
        for key in self._order:
            path, kind, name = key
            group = App.ParamGet(path)
            original = self._original[key]
            if original is None and key in self._absent_defaults:
                getattr(group, _SETTERS[kind])(name, self._absent_defaults[key])
            elif original is None:
                getattr(group, _REMOVERS[kind])(name)
            elif _current(group, kind, name) != original:
                getattr(group, _SETTERS[kind])(name, original)
        self._original.clear()
        self._order.clear()

    def __bool__(self) -> bool:
        return bool(self._order)
