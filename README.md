<h1 align="center">
  <img src="freecad/NyroUI/resources/icons/NyroUI.svg" alt="" height="56"><br>
  Nyro UI
</h1>

<p align="center"><b>A modern, clean interface for FreeCAD.</b><br>
A ribbon sorted by task, command search, a ring menu at your cursor, a light and dark theme, and recompute errors fixed with one click. Switch it on and off with <code>Ctrl+Shift+U</code>; your models, workbenches and macros stay exactly the same.</p>

<p align="center">
  <a href="https://github.com/nyrosmith/freecad-nyroui/releases"><img src="https://img.shields.io/github/v/release/nyrosmith/freecad-nyroui" alt="Release"></a>
  <img src="https://img.shields.io/badge/FreeCAD-26.3%2B-c4002b" alt="FreeCAD 26.3+">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nyrosmith/freecad-nyroui" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#getting-started"><b>Install</b></a> ·
  <a href="docs/features.md"><b>All features</b></a> ·
  <a href="docs/user-guide.md"><b>User guide</b></a>
</p>

## At a glance

- **Clean and modern:** a light and a dark theme, the model tree and the properties float over the 3D view, so your model gets the whole window.
- **Tabs by task, not by workbench:** Solid, Sketch, Assembly, Drawing… Each group shows what you use most, the rest is one click away.
- **Commands come to you:** `Ctrl+F` finds any command by name; `Shift+Space` opens a ring of the commands that fit your selection, right at the cursor.
- **Errors fixed in one click:** a fillet that is too large gets *Use 24 mm*, an open sketch *Close gap*, a typo in a formula *Use Thickness*.
- **Numbers at a glance:** select an edge or a face and its length, diameter or area appears; all parameters of the document sit in one panel.
- **Look inside your part:** point at a feature in the model tree and see what it adds or removes; roll back the history; isolate a body, a face or a feature with `Shift+I`.
- **Straight to the printer:** *Open in slicer* opens your part in PrusaSlicer, OrcaSlicer, Bambu Studio, Cura and others.
- **Yours to shape:** change the ribbon and every ring menu by drag and drop, right inside FreeCAD.
- **Nothing to lose:** `Ctrl+Shift+U` brings back classic FreeCAD at any time, without a restart; your model changes only when you click a fix.

![FreeCAD's classic interface, then Nyro UI switched on: task tabs, command search, ring menu, double-click on a face, rollback in the model tree, a fillet too large fixed with one click in the error pill, editing the ribbon and the ring menus, back to classic](docs/images/demo.gif)

## A calm, modern interface

The classic toolbars, menus and docked panels give way to one ribbon and two panels floating over the model. Underneath it is the same FreeCAD: every workbench, command, addon and macro keeps working.

![Nyro UI in the light theme: the ribbon with the Solid tab, the model tree floating on the left, the property card on the right](docs/images/light_overview.png)

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/images/dark_overview.png" alt="Ribbon with task tabs above a part">
<h3>Ribbon with task tabs</h3>
Solid, Sketch, Assembly, Drawing… instead of toolbars per workbench. While you sketch, an <i>Edit Sketch</i> tab appears.
</td>
<td width="50%" valign="top">
<img src="docs/images/dark_search_zoom.png" alt="Command search with results for “pattern”">
<h3>Find any command</h3>
<code>Ctrl+F</code>, a few letters, Enter. Also finds commands that are not in the ribbon, and shows where they live.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/dark_ring_zoom.png" alt="Ring menu with commands for a selected face">
<h3>Ring menu at your cursor</h3>
<code>Shift+Space</code>: the commands for a face, an edge, a sketch or a body. Hold the key, point, release.
</td>
<td valign="top">
<img src="docs/images/dark_rollback.png" alt="Rollback line in the model tree, the last feature faded">
<h3>Roll back the history</h3>
Drag the line below the last feature to see and edit your part as it was earlier.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/dark_selection_info.png" alt="A hole edge selected, the pill below the model shows its diameter and radius">
<h3>Measures at a glance</h3>
Length, diameter, area, distance or angle of the selection, below the model. A click copies a value.
</td>
<td valign="top">
<img src="docs/images/dark_parameters.png" alt="The Parameters page of the card: Corner, Spare and Thickness, Thickness being edited, and the named sketch dimensions HoleLeft and HoleRight">
<h3>Parameters in one place</h3>
Variables, spreadsheet aliases and named sketch dimensions, edited in place. The model follows.
</td>
</tr>
</table>

## Errors you can fix in one click

FreeCAD marks a failed feature with a red icon, and everything after it fails too. Nyro UI names **the one feature that caused it** in a bar at the top of the 3D view, says what is wrong **in plain words** and offers **the button that fixes it**. A fillet that is too large, for example, gets the largest size that still works on its edges.

![A plate with its sizes in the parameter card. The corner radius is set to 30 mm: the pill at the top says “Too large for its edges · works up to 24 mm”, a click on “Use 24 mm” fixes the model. The countersink of the holes set to 12 mm: “works up to 9.9 mm”, one click, fixed.](docs/images/fillet_fix.gif)

| When this happens | Nyro UI says | and offers |
|---|---|---|
| Fillet or chamfer too large | *Too large for its edges · works up to 24 mm* | **Use 24 mm** |
| Sketch not closed | *2 open ends · gap 2.5 mm*, the ends marked red in the 3D view | **Close gap** |
| Typo in a formula | *Height: “Thicknes” not found* | **Use Thickness** |
| Pocket or pad pointing the wrong way | *Changes nothing: probably points the wrong way* | **Reverse direction** |
| Error right after a change | *after “Change Radius”* | **Undo** |
| Redundant or conflicting sketch constraints | *redundant: Distance 12 mm (#3)*, *in conflict: …* | **Remove redundant**, **Edit sketch** |
| Edge or face lost after a change upstream | *Reference lost: Edge12 of Pad no longer exists* | **Choose new reference** |
| A body that falls apart into several solids | *The result falls apart into several solids* | **Allow several solids** |
| Spreadsheet cell with a typo | *B1: Property 'widht' not found* | **Use width**, **Go to B1** |
| Link into a file that was moved | *The linked file cannot be found: “Lib.FCStd” not found* | **Find file…** |

Every fix is one undo step. Errors of Part Design, Sketcher, Part, Draft, Spreadsheet and Assembly are recognized, in English and German; a message Nyro UI does not know is shown as FreeCAD writes it.

## Make it yours

The ribbon and the ring menus are fully editable, right inside FreeCAD. Right-click the ribbon → *Customize ribbon…* and drag commands between groups, pin the ones you use most, hide what you never need. Right-click a button of the open ring to replace it, or edit every ring in Preferences → Nyro UI → Ring menu. Export your whole setup as one file and take it to another computer.

![The ribbon in edit mode: every group shows all its commands with + buttons, Add commands…, Reset to default, Undo, Cancel and Done](docs/images/dark_ribbon_edit.png)

## Getting started

Requires **FreeCAD 26.3 or newer**; no additional Python packages. Installing takes about a minute. Developed and tested on Linux; reports from Windows and macOS are very welcome.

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

- **[All features](docs/features.md):** everything Nyro UI does, area by area, with pictures
- **[User guide](docs/user-guide.md):** shortcuts, settings, the ribbon and ring editors, known limitations
- **[Development](docs/development.md):** architecture, tests, translations

## Feedback

Feedback, ideas and bug reports are very welcome in [Issues](https://github.com/nyrosmith/freecad-nyroui/issues). For a bug, *Tools → Nyro UI → Copy diagnostics* puts the details on the clipboard.

## Related projects

Nyro UI is part of a small set of tools for makers:

- [snaptrace](https://github.com/nyrosmith/snaptrace): photograph a part and get a to-scale FreeCAD sketch
- [shapesmith](https://github.com/nyrosmith/shapesmith): cookie cutters, key tags, signs and laser-cut boxes in the browser
- [Kramuri](https://github.com/nyrosmith/kramuri): a self-hosted library for laser, 3D printing and CAD files

## License

MIT, see [LICENSE](LICENSE).
