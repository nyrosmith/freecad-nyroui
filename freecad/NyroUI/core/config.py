# SPDX-License-Identifier: MIT
"""Central loading, validation and saving of layout configuration files.

Every component owns one configuration section (e.g. "ribbon"). The bundled
default lives in resources/layout/<section>.json and is never modified. User
changes are stored as a complete copy in the user data directory
(NyroUI/<section>.json). Each component supplies the validator for its
section; this module only handles files, fallbacks and error reporting.
"""

import json
import os
from typing import Any, Callable

import FreeCAD as App

from . import paths

Validator = Callable[[Any], Any]


class ConfigError(ValueError):
    """Raised by validators for structurally invalid configuration data."""


class Store:
    def __init__(self, section: str, validate: Validator):
        self.section = section
        self._validate = validate

    @property
    def default_path(self) -> str:
        return paths.resource("layout", self.section + ".json")

    @property
    def user_path(self) -> str:
        return paths.user_dir(self.section + ".json")

    def has_user_changes(self) -> bool:
        return os.path.exists(self.user_path)

    def load(self):
        """Returns the validated user configuration, falling back to the default."""
        if self.has_user_changes():
            try:
                return self._validate(_read_json(self.user_path))
            except (OSError, ValueError) as exc:
                App.Console.PrintWarning(
                    "Nyro UI: invalid %s configuration in %s (%s). Using defaults.\n"
                    % (self.section, self.user_path, exc)
                )
        return self.load_default()

    def load_default(self):
        return self._validate(_read_json(self.default_path))

    def save(self, data: dict) -> None:
        self._validate(data)
        _write_json(self.user_path, data)

    def reset(self) -> None:
        if self.has_user_changes():
            os.remove(self.user_path)

    def export_to(self, path: str, data: dict) -> None:
        _write_json(path, data)

    def import_from(self, path: str) -> None:
        """Validates the file first; an invalid file leaves the current config untouched."""
        data = _read_json(path)
        self._validate(data)
        _write_json(self.user_path, data)


def _read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# Small helpers for validators -------------------------------------------------

def require(data: dict, key: str, kind, where: str):
    if not isinstance(data, dict) or key not in data:
        raise ConfigError("%s: missing '%s'" % (where, key))
    value = data[key]
    if not isinstance(value, kind):
        raise ConfigError("%s: '%s' has wrong type" % (where, key))
    return value


def optional(data: dict, key: str, kind, default, where: str):
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, kind):
        raise ConfigError("%s: '%s' has wrong type" % (where, key))
    return value
