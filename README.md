<h1 align="center">
  <img src="freecad/NyroUI/resources/icons/NyroUI.svg" alt="" height="56"><br>
  Nyro UI
</h1>

<p align="center"><b>FreeCAD, without the toolbar hunt.</b><br>
A modern interface you can switch on and off with one shortcut: ribbon, command search, a ring menu at your cursor, a model tree you can roll back and recompute errors explained in plain words. Your models, workbenches and macros stay exactly the same.</p>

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

![FreeCAD's classic interface, then Nyro UI switched on: task tabs, command search, ring menu, double-click on a face, rollback in the model tree, editing the ribbon and the ring menus, back to classic](docs/images/demo.gif)

## Why Nyro UI?

- **You don't need to know which workbench a tool lives in.** Tabs are sorted by task (Solid, Sketch, Assembly, Drawing…), and the search finds every command by name.
- **The tools you need come to you.** Select a face, a sketch or a body and the ring menu at your cursor offers what fits right now.
- **Errors you can understand.** When a recompute fails, Nyro UI names the feature that broke, says why in plain words and offers the button that fixes it, instead of a red icon and a cryptic message.
- **Nothing to lose.** `Ctrl+Shift+U` switches back to classic FreeCAD at any time, without a restart. Nyro UI never touches your files.
- **It is yours to shape.** Every ribbon tab and every ring menu can be changed by drag and drop, no config files needed.

## When something breaks, you know why

FreeCAD marks a failed feature with a red icon and puts an English message into a panel you rarely see. Everything after it is not recomputed either, and it is often unclear where the problem started.

Nyro UI shows **the one feature that caused it**, explains the problem in plain words (*the sketch is not closed*, *the fillet does not fit*, *reference lost*…) and offers **the action that usually fixes it**: *Edit sketch*, *Edit*, *Show*. Features that fail only because of it are counted as follow-up errors, not listed as problems of their own. Fix the cause and everything disappears.

![A failed fillet named as the cause, with Edit and Show buttons and “2 follow-up errors”; in the model tree the fillet is framed red and the pocket after it dashed](docs/images/dark_errors_zoom.png)

Where it can, Nyro UI goes further than an explanation: a fillet or chamfer that is too large gets **the largest size that works**, one click to use it; a sketch that is not closed gets **its open ends marked in the 3D view** and a button that closes small gaps; a formula with a typo gets **the name it probably meant** (*Use Thickness*); a pocket that cuts into the air gets **Reverse direction**. An error that appeared right after a change says **after “Change Radius”** with *Undo*; conflicting or redundant sketch constraints are named; a lost edge or face is named with *Choose new reference*. Not only in Part Design: spreadsheet cells with errors get **Go to B1**, a link into a moved file gets **Find file…**, and Part, Draft and Assembly errors are explained too.

![A fillet too large: Use 24 mm. A pocket on an open sketch: the gap is marked red, Close gap. A formula naming “Thicknes”: Use Thickness. A pocket that changes nothing: Reverse direction](docs/images/error_fixes.gif)

## Highlights

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/images/dark_overview.png" alt="Ribbon with task tabs above a part">
<h3>Ribbon with task tabs</h3>
Solid, Sketch, Assembly, Drawing… instead of toolbars per workbench. Each group shows its most used commands; the rest is one click away. While you sketch, an <i>Edit Sketch</i> tab appears.
</td>
<td width="50%" valign="top">
<img src="docs/images/dark_search_zoom.png" alt="Command search with results for “pattern”">
<h3>Find any command</h3>
<code>Ctrl+F</code>, type a few letters, press Enter. Shows where the command lives in the ribbon, and finds commands that are not in the ribbon at all.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/dark_ring_zoom.png" alt="Ring menu with commands for a selected face">
<h3>Ring menu at your cursor</h3>
<code>Shift+Space</code> opens the commands that fit your selection: a face, an edge, a sketch, a body. Hold the key, point, release: done.
</td>
<td valign="top">
<img src="docs/images/dark_rollback.png" alt="Rollback line in the model tree, the last feature faded">
<h3>Roll back the history</h3>
Drag the line below the last feature to see and edit your part as it was earlier. Features after the line fade out.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/dark_selection_info.png" alt="A hole edge selected, the pill below the model shows its diameter and radius">
<h3>Measures at a glance</h3>
Select an edge, a face, two points or a whole part: its length, diameter, area, distance, angle or size appears below the model. Click a value to copy it.
</td>
<td valign="top">
<img src="docs/images/dark_parameters.png" alt="The Parameters page of the card with Corner, Spare and Thickness, Thickness being edited">
<h3>Parameters in one place</h3>
All variables, spreadsheet aliases and named sketch dimensions of your document in the card on the right. Change a value and the model follows; the tooltip shows where it is used.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/light_overview.png" alt="Nyro UI in the light theme">
<h3>Light and dark</h3>
A calm theme for the whole interface, with the model tree and the properties floating over the 3D view.
</td>
<td valign="top">
<img src="docs/images/dark_sketch.png" alt="Editing a sketch with the Edit Sketch tab">
<h3>Small things that save time</h3>
Double-click a face to edit the feature that made it. Undo shows which step it undoes. A dot on Save shows unsaved changes. Optional search above the model tree.
</td>
</tr>
</table>

## Make it yours

Many people don't notice at first: **the ribbon and the ring menus are fully editable**, right inside FreeCAD.

**Edit the ribbon in place.** Right-click the ribbon → *Customize ribbon…*. The ribbon turns into an editor: drag commands between groups, pin the ones you use most, add commands from the library, hide what you never need. *Done* saves, *Cancel* forgets.

![The ribbon in edit mode: every group shows all its commands, plus buttons, Undo, Cancel and Done](docs/images/dark_ribbon_edit.png)

**Or just one group:** right-click a command, also in a group menu, → *Edit group…*. The group lifts out of the ribbon with its menu open below it: drag commands into the order you want, from the menu into the ribbon and back.

<img src="docs/images/dark_edit_group_menu.png" alt="Right click on Defeaturing in the Modify menu: the menu stays open, the context menu offers Edit group “Modify”" width="480">

**Change a ring right where it is.** Right-click a button of the open ring to replace or remove its command, or a free place to add one. The ring stays open and shows the result at once; a command can be in a ring as often as you like.

**Edit the ring menus.** Preferences → Nyro UI → Ring menu → *Edit ring menus…*. On the left, every workbench and situation (*Face selected*, *Sketch selected*…); on the right, its ring. Click *+* to add a command, drag to move. Workbenches you add later, including addons, get a ring made from their toolbars automatically.

![The ring editor: workbenches and situations on the left, the ring of “Sketch selected” on the right](docs/images/dark_ring_editor.png)

**Take your setup with you.** Export everything (settings, ribbon, ring menus, shortcuts) as one file and import it on another computer.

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

- **[All features](docs/features.md):** everything Nyro UI does, with pictures
- **[User guide](docs/user-guide.md):** shortcuts, settings, editing the ribbon and the ring menus, known limitations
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
