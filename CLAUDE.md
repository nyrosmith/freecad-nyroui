# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

Nyro UI is a FreeCAD addon (FreeCAD 26.3+, Python 3.10+) that replaces the classic interface with a ribbon, command search, ring menu, rollback in the model tree, overlay panels and a light/dark theme. It can be switched off at runtime and restores the original interface exactly.

- Code lives in `freecad/NyroUI` (namespaced addon layout, entry point `init_gui.py`).
- Architecture, module responsibilities, decisions and FreeCAD quirks: `docs/Architecture.md`. Read it before changing a component.
- Integration tests: `tools/tests/README.md`.

## Rules

- Only the Python standard library and FreeCAD's `PySide` wrapper (`from PySide import ...`). No third-party packages, no vendoring, no `sys.path` changes.
- No network access and no expensive work at startup; workbenches are loaded on demand.
- Every component changes exactly one aspect of the interface and must undo it exactly. Parameter changes go through `core/params.py`.
- `core/mainwindow.py` is the only module that touches FreeCAD-internal widgets and signals. `core` never imports components; components do not access each other's internals.
- No polling: use signals and observers.
- Every source file starts with `# SPDX-License-Identifier: MIT`.
- Texts shown to the user go through `core/i18n.py`; after changing them update the German translation (see below).

## Commands

```
# lint
python3 -m pyflakes freecad
bandit -r freecad

# translations
python3 tools/update_translations.py de
pyside6-lrelease freecad/NyroUI/resources/translations/NyroUI_de.ts

# integration tests (needs FREECAD, FREECAD_USER_HOME, NYROUI_TEST_OUT, xvfb-run)
tools/tests/reset_profile.sh
tools/tests/run.sh tools/tests/setup_enable_nyroui.py
tools/tests/run.sh tools/tests/ribbon_tabs_edit.py 1366x768

# README screenshots
tools/screenshots.py
```

There is no build step. The compiled translation `NyroUI_de.qm` is committed because the Addon Manager installs the repository as is.

## Releases

- `main` is the branch the Addon Manager installs: it ships the head of `main` (no tags), so every merge into `main` is a release.
- `main` and `develop` are protected: changes only through pull requests.
- Feature branches start from `main` and never take in `develop`; their pull requests target `develop`. After a release they are updated from `main`.
- A release happens only on the maintainer's approval: a branch from `develop` increases `<version>` and `<date>` in `package.xml` and adds an entry to `CHANGELOG.md` (pull request into `develop`), then a pull request `develop` → `main`, and after the merge a tag `vX.Y.Z`.
- Addon Index requirements: https://freecad.github.io/Addon-Academy/Topics/Addon-Index/Index/Qualities.html
