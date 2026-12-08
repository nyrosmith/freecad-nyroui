# Nyro UI

A modern, clean user interface for FreeCAD 26.3 and newer. FreeCAD keeps working the way it does; only the interface changes. One shortcut switches between Nyro UI and the original FreeCAD interface at any time, without a restart.

![Nyro UI, dark theme](docs/images/dark_overview.png)

![Nyro UI, light theme](docs/images/light_overview.png)

## Features

- **Ribbon with task-oriented tabs** (Solid, Sketch, Primitives, Surface, Assembly, Drawing, Inspect) instead of the classic toolbars. A tab can combine commands from several workbenches; its tooltip describes what it contains.
- **Context tab:** while a sketch is being edited, the tab *Edit Sketch* appears. The other tabs are locked until the edit is finished.
- **Automatic tabs** for workbenches the layout does not cover (for example addons), built from their own toolbars.
- **Fits any window width:** when a page does not fit, groups shrink step by step (large → medium → small → one button with a menu), less important groups first. Commands that do not fit into a group are available from ▾ next to the group title. Tabs that do not fit go into the » menu.
- **Command search** (`Ctrl+F` or the search field at the top right) finds every FreeCAD command, including commands that are not in the ribbon, and shows the tab and group where it is located.
- **Ring menu** at the mouse position with the commands that fit the situation: sketch editing, a selected face, edge, vertex or object, or general commands.
- **Feature timeline** of the active PartDesign body below the 3D view. Click selects, double-click edits, right-click opens a menu. Dragging the marker moves the tip of the body.
- **Overlay panels:** model tree, properties and tasks float over the 3D view (FreeCAD's own overlay mode).
- **Light and dark theme** for the whole interface, built on FreeCAD's theme system. Automatic mode follows the selected FreeCAD theme; *Off* keeps the FreeCAD theme.
- **Quick access** (new, open, save, undo, redo), **main menu** (☰, contains FreeCAD's original menus), **selection filter**, **workbench selector** and a **shortcut overview** (?).
- **Auto-hide:** the ribbon can collapse to its tab row; a click on a tab opens the page as a popup.

| Ring menu | Command search | Sketch editing |
|---|---|---|
| ![Ring menu](docs/images/dark_ring.png) | ![Command search](docs/images/dark_search.png) | ![Sketch editing](docs/images/light_sketch.png) |

## Requirements

- FreeCAD 26.3 or newer
- No additional Python packages

Tested on Linux. Windows and macOS are not tested yet.

## Installation

**Addon Manager** (once the addon is listed in the FreeCAD Addon Index): Tools → Addon Manager → search for *Nyro UI* → Install, then restart FreeCAD.

**Manually:** clone or copy this repository into FreeCAD's `Mod` folder and restart FreeCAD. The Python console shows the folder with `App.getUserAppDataDir()`.

```
cd <UserAppData>/Mod
git clone https://github.com/nyrosmith/freecad-nyroui.git FreeCAD-NyroUI
```

## Usage

| Action | How |
|---|---|
| Switch between Nyro UI and the original interface | `Ctrl+Shift+U` or Tools → Toggle Nyro UI |
| Search a command | `Ctrl+F` or the search field at the top right |
| Open the ring menu | `Shift+Space` (optionally also a mouse side button) |
| Show the shortcuts | ? at the top right (also shown when Nyro UI is turned on for the first time) |
| Settings | gear icon at the top right, Tools → Nyro UI settings… or Edit → Preferences → Nyro UI |
| Recovery | Tools → Restore original interface |

The last used mode is kept across restarts. Before FreeCAD closes, Nyro UI restores the original interface, so FreeCAD never stores a Nyro UI layout as its own.

### Ring menu

- Click an entry to run it. The direction from the center counts, so the entry does not have to be hit exactly.
- Faster: hold the shortcut, move the mouse towards the entry and release the key.
- Entries with › open a second level. The center goes back or closes the menu; `Esc` or a right click also closes it.
- Only the side buttons (back/forward) can be used as mouse button: depending on the navigation style, the right and middle buttons already rotate, pan or open the context menu.

## Configuration

Edit → Preferences → Nyro UI:

- Turn Nyro UI on or off; shortcuts for switching and for the command search (checked for conflicts)
- Theme: automatic, dark, light or off
- Default button size, button labels, auto-hide
- **Edit layout…**: order of tabs, groups and commands; hide tabs and groups; button size per tab, group and command; pin commands (always visible) or move them into the ▾ menu; custom groups with any commands
- Import, export and reset the layout
- Ring menu: shortcut, mouse button, **Edit ring menus…** (commands and submenus per situation), reset
- Overlay panels and timeline on or off

The ribbon and the ring menus are JSON files. The default files are in `freecad/NyroUI/resources/layout/` (`ribbon.json`, `ringmenu.json`) and are never changed. Your changes are stored under the same name in the folder `NyroUI` of FreeCAD's user data folder.

### Custom icons

An SVG file named after a command ID (for example `PartDesign_Pad.svg`) in the folder `NyroUI/icons` of the user data folder replaces the FreeCAD icon in the ribbon. Icons drawn with `currentColor` take the text color of the theme.

## Known limitations

- Toolbars that addons add to workbenches with a fixed tab (for example PartDesign) do not appear in the ribbon automatically. They are available through the main menu and can be added with the layout editor.
- Dialogs of other addons with hard-coded colors can look out of place in the dark theme.
- Third-party addons such as SheetMetal or Fasteners are not tested yet; automatic tabs are tested with Draft and Mesh.

## Translations

English and German are included. To update the German translation after text changes:

```
python3 tools/update_translations.py de
pyside6-lrelease freecad/NyroUI/resources/translations/NyroUI_de.ts
```

## Development

- Architecture: [docs/Architecture.md](docs/Architecture.md)
- Integration tests: [tools/tests/README.md](tools/tests/README.md)
- README screenshots: `tools/screenshots.py`

## License

MIT, see [LICENSE](LICENSE).
