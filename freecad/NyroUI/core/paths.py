# SPDX-License-Identifier: MIT
"""File system locations of bundled resources and per-user data."""

import os

import FreeCAD as App

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOURCES_DIR = os.path.join(PACKAGE_DIR, "resources")


def resource(*parts: str) -> str:
    return os.path.join(RESOURCES_DIR, *parts)


def user_dir(*parts: str) -> str:
    """Per-user Nyro UI data directory (created on demand)."""
    base = os.path.join(App.getUserAppDataDir(), "NyroUI")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, *parts)
