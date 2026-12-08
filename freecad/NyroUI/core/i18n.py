# SPDX-License-Identifier: MIT
"""Translation helpers. All user-visible strings go through translate()."""

import FreeCAD as App

CONTEXT = "NyroUI"


def translate(text: str) -> str:
    return App.Qt.translate(CONTEXT, text)


def QT_TRANSLATE_NOOP(_context: str, text: str) -> str:  # noqa: N802 - Qt naming
    """Marks a string for extraction without translating it at definition time."""
    return text
