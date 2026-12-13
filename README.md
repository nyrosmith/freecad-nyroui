<h1 align="center">
  <img src="freecad/NyroUI/resources/icons/NyroUI.svg" alt="" height="56"><br>
  Nyro UI
</h1>

<p align="center"><b>FreeCAD that tells you what broke, and how to fix it.</b><br>
Recompute errors in plain words with a one-click fix, a ribbon sorted by task, command search and a ring menu at your cursor. Switch it on and off with <code>Ctrl+Shift+U</code>; your models, workbenches and macros stay exactly the same.</p>

<p align="center">
  <a href="https://github.com/nyrosmith/freecad-nyroui/releases"><img src="https://img.shields.io/github/v/release/nyrosmith/freecad-nyroui" alt="Release"></a>
  <img src="https://img.shields.io/badge/FreeCAD-26.3%2B-c4002b" alt="FreeCAD 26.3+">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nyrosmith/freecad-nyroui" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#getting-started"><b>Install</b></a> ·
  <a href="docs/features.md"><b>All features</b></a> ·
  <a href="docs/user-guide.md"><b>User guide</b></a><br>
  <sub>Free and MIT · back to classic FreeCAD with one shortcut, no restart · changes your model only when you click a fix</sub>
</p>

![FreeCAD's classic interface, then Nyro UI switched on: task tabs, command search, ring menu, double-click on a face, rollback in the model tree, a fillet too large fixed with one click in the error pill, editing the ribbon and the ring menus, back to classic](docs/images/demo.gif)

## Fillet failed? One click to the largest size that works

Every FreeCAD user knows this one: the fillet or chamfer is a little too large, FreeCAD only reports that it failed, and you start guessing. Smaller value, recompute, still red, smaller again.

**Nyro UI does the guessing for you.** It tries the edges you picked, finds **the largest radius or chamfer size that still works**, rounded down to a friendly value, and puts it on a button: *Use 24 mm*. One click and your model is back, and `Ctrl+Z` takes it back. If the size comes from a parameter or a spreadsheet alias, Nyro UI changes the parameter, so your formulas stay intact.

![A plate with its sizes in the parameter card. The corner radius is set to 30 mm: the pill at the top says “Too large for its edges · works up to 24 mm”, a click on “Use 24 mm” fixes the model. The countersink of the holes set to 12 mm: “works up to 9.9 mm”, one click, fixed.](docs/images/fillet_fix.gif)

## Errors in plain words, with the button that fixes them

FreeCAD marks a failed feature with a red icon and puts a technical message into a panel you rarely look at. Everything after it fails too, and it is often unclear where the problem started.

Nyro UI shows **the one feature that caused it** in a bar at the top of the 3D view (the *pill*), says what is wrong **in plain words** and offers **the button that fixes it**. Features that fail only because of it are counted as follow-up errors, not listed as problems of their own. Fix the cause and the whole chain is green again.

![A pocket on a sketch that is 2.5 mm short of closed: the open ends are marked red, a click on Close gap closes it. A formula naming “Thicknes”: Use Thickness. A pocket that cuts into the air: Reverse direction.](docs/images/error_fixes.gif)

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

Errors of Part Design, Sketcher, Part, Draft, Spreadsheet and Assembly are recognized, in English and German; a message Nyro UI does not know is shown as FreeCAD writes it. Every fix is one undo step.

![A failed fillet named as the cause: “Too large for its edges · works up to 24.00 mm”, the buttons Use 24.00 mm, Edit and Show, and “2 follow-up errors”; in the model tree the fillet is framed red and the pocket after it dashed](docs/images/dark_errors_zoom.png)

## Why Nyro UI?

- **Errors you can fix in one click.** Plain words instead of a red icon, and for the common cases the button that repairs the model.
- **You don't need to know which workbench a tool lives in.** Tabs are sorted by task (Solid, Sketch, Assembly, Drawing…), and the search finds every command by name.
- **The tools you need come to you.** Select a face, a sketch or a body and the ring menu at your cursor offers what fits right now.
- **Nothing to lose.** `Ctrl+Shift+U` switches back to classic FreeCAD at any time, without a restart. Nyro UI changes your model only when you click a fix, and each fix is one undo step.
- **It is yours to shape.** Every ribbon tab and every ring menu can be changed by drag and drop, no config files needed.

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
<img src="docs/images/dark_parameters.png" alt="The Parameters page of the card: Corner, Spare and Thickness, Thickness being edited, and the named sketch dimensions HoleLeft and HoleRight">
<h3>Parameters in one place</h3>
All variables, spreadsheet aliases and named sketch dimensions of your document in the panel on the right (*ƒx*). Change a value and the model follows; the tooltip shows where it is used.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/images/light_overview.png" alt="Nyro UI in the light theme">
<h3>Light and dark</h3>
A calm theme for the whole interface, with the model tree and the properties floating over the 3D view.
</td>
<td valign="top">
<img src="docs/images/dark_tree_search.png" alt="The search field above the model tree filters the tree">
<h3>Small things that save time</h3>
Double-click a face to edit the feature that made it. Undo shows which step it undoes. A dot on Save shows unsaved changes. Optional search above the model tree.
</td>
</tr>
</table>

## Make it yours

Many people don't notice at first: **the ribbon and the ring menus are fully editable**, right inside FreeCAD.

**Edit the ribbon in place.** Right-click the ribbon → *Customize ribbon…*. The ribbon turns into an editor: drag commands between groups, pin the ones you use most, add commands from the library, hide what you never need. *Done* saves, *Cancel* forgets.

![The ribbon in edit mode: every group shows all its commands with + buttons, Add commands…, Reset to default, Undo, Cancel and Done](docs/images/dark_ribbon_edit.png)

**Or just one group:** right-click a command, also in a group menu, → *Edit group…*. The group lifts out of the ribbon with its menu open below it: drag commands into the order you want, from the menu into the ribbon and back.

<img src="docs/images/dark_edit_group_menu.png" alt="Right click on Defeaturing in the Modify menu: the menu stays open, the context menu offers Edit group “Modify”" width="480">

**Change a ring right where it is.** Right-click a button of the open ring to replace or remove its command, or a free place to add one. The ring shows the result at once; a command can be in a ring as often as you like.

**Edit the ring menus.** Preferences → Nyro UI → Ring menu → *Edit ring menus…*. On the left, every workbench and situation (*Face selected*, *Object selected*…, with special cases such as *Sketch selected*); on the right, its ring. Click *+* to add a command, drag to move. Workbenches you add later, including addons, get a ring made from their toolbars automatically.

![The ring editor: workbenches and situations on the left, the ring of “Sketch selected” on the right](docs/images/dark_ring_editor.png)

**Take your setup with you.** Export everything (settings, ribbon, ring menus, shortcuts) as one file and import it on another computer.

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
