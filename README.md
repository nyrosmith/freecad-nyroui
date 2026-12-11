<h1 align="center">
  <img src="freecad/NyroUI/resources/icons/NyroUI.svg" alt="" height="56"><br>
  Nyro UI
</h1>

<p align="center"><b>A modern, switchable interface for FreeCAD.</b><br>
Ribbon, command search, ring menu and a model tree with rollback. One shortcut takes you back to classic FreeCAD.</p>

<p align="center">
  <a href="https://github.com/nyrosmith/freecad-nyroui/releases"><img src="https://img.shields.io/github/v/release/nyrosmith/freecad-nyroui" alt="Release"></a>
  <img src="https://img.shields.io/badge/FreeCAD-26.3%2B-c4002b" alt="FreeCAD 26.3+">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nyrosmith/freecad-nyroui" alt="License: MIT"></a>
</p>

![FreeCAD's classic interface, then Nyro UI switched on: ribbon, command search, ring menu, rollback in the model tree, double-click on a face](docs/images/demo.gif)

## What is it?

FreeCAD is powerful, but its interface is dense: dozens of toolbars spread over many workbenches. **Nyro UI** gives FreeCAD a clean, task-oriented interface without changing how FreeCAD works. Your models, workbenches and macros stay the same.

**Who is it for?** Anyone who designs parts in FreeCAD regularly and would like a calmer, more modern workspace. It is especially helpful if you come from other CAD tools and look for commands in the wrong toolbar. One shortcut (`Ctrl+Shift+U`) switches between Nyro UI and the original interface at any time, without a restart, so trying it out is risk-free.

## Highlights

- **Ribbon with task tabs** (Solid, Sketch, Assembly, Drawing…) instead of toolbars sorted by workbench. Each group shows only its most used commands; the rest is one click away in the group menu. It adapts to any window width.
- **Command search** (`Ctrl+F`) finds every FreeCAD command, even ones that aren't in the ribbon.
- **Ring menu** at the mouse cursor offers the commands that fit what you have selected.
- **Double-click a face** to edit the feature that made it.
- **Rollback in the model tree**: a line below the tip of each body; drag its handle to roll back.
- **Light and dark theme** for the whole interface, plus floating overlay panels for the model tree and properties.
- **Fully customizable:** right-click a command to pin it to the ribbon or move it into the group menu; a layout editor for tabs, groups, commands and ring menus.

| Ring menu | Command search | Sketch editing |
|---|---|---|
| ![Ring menu](docs/images/dark_ring.png) | ![Command search](docs/images/dark_search.png) | ![Sketch editing](docs/images/light_sketch.png) |

## Getting started

Requires **FreeCAD 26.3 or newer**; no additional Python packages.

1. **Install:** Nyro UI is not in the Addon Manager's index yet. Add this repository to the Addon Manager once:
   1. Edit → Preferences → Addon Manager, under *Custom repositories* click **+**
   2. *Repository URL:* `https://github.com/nyrosmith/freecad-nyroui`, *Branch:* `main`, then OK and OK
   3. Tools → Addon Manager, search for *Nyro UI*, click Install and restart FreeCAD

   Updates then arrive through the Addon Manager like for any other addon. Alternatively, clone the repository into FreeCAD's `Mod` folder (the Python console shows its parent folder with `App.getUserAppDataDir()`):
   ```
   cd <UserAppData>/Mod
   git clone https://github.com/nyrosmith/freecad-nyroui.git FreeCAD-NyroUI
   ```
2. **Switch on:** press `Ctrl+Shift+U` or use Tools → Nyro UI → Toggle Nyro UI. An overview of the shortcuts appears the first time.
3. **Something wrong?** Tools → Nyro UI → Restore original interface always brings back classic FreeCAD.

## Documentation

- [User guide](docs/user-guide.md): shortcuts, ring menu, configuration, layout editor, custom icons, known limitations
- [Development](docs/development.md): architecture, tests, translations

## Status

Version 1.2, tested on Linux. Windows and macOS have not been tested yet. Bug reports and feedback are welcome in [Issues](https://github.com/nyrosmith/freecad-nyroui/issues).

## Related projects

Nyro UI is part of a small set of tools for makers:

- [snaptrace](https://github.com/nyrosmith/snaptrace): photograph a part and get a to-scale FreeCAD sketch
- [shapesmith](https://github.com/nyrosmith/shapesmith): cookie cutters, key tags, signs and laser-cut boxes in the browser
- [Kramuri](https://github.com/nyrosmith/kramuri): a self-hosted library for laser, 3D printing and CAD files

## License

MIT, see [LICENSE](LICENSE).
