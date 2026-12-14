# All features

← [Back to README](../README.md) · Settings, editors and shortcuts: [User guide](user-guide.md)

Everything Nyro UI adds to FreeCAD, area by area. All of it disappears when you switch Nyro UI off (`Ctrl+Shift+U`), and comes back when you switch it on.

- [Look and panels](#look-and-panels)
- [Ribbon](#ribbon)
- [Command search](#command-search)
- [Ring menu](#ring-menu)
- [Errors in plain words](#errors-in-plain-words)
- [Model tree](#model-tree)
- [3D view](#3d-view)
- [Open in slicer](#open-in-slicer)
- [Make it yours](#make-it-yours)
- [Safety and setup](#safety-and-setup)

## Look and panels

![Nyro UI in the light theme](images/light_overview.png)

- **Light and dark theme** for the whole interface, built on FreeCAD's own theme system; *automatic* follows the FreeCAD theme you selected, *off* keeps it. The 3D view, sketch and editor colors match.
- **Floating panels** (FreeCAD's overlay mode): the model tree floats over the 3D view on the left, one card on the right shows **Data**, **View**, **ƒx** (parameters) or **Tasks**. The model gets the whole window.
- **The card follows your work:** when a task starts (for example Pad) it switches to Tasks, and back when the task ends. With nothing selected it shrinks to its buttons and a short hint, so the model stays visible. Drag its left edge to change its width; Nyro UI keeps it.
- **Calm details:** the tree is at most 300 px wide and shows its scroll bar only while it scrolls; the navigation cube is smaller and fainter while you work elsewhere.

## Ribbon

![The ribbon with the Solid tab](images/dark_ribbon.png)

- **Tabs by task, not by workbench:** Solid, Sketch, Primitives, Assembly, Drawing, Inspect, Surface. One tab can hold commands from several workbenches; the right workbench is loaded when you need it. A tab's tooltip says what it contains.
- **Edit Sketch tab** while a sketch is open, with the drawing and constraint tools; the other tabs wait until you close the sketch.
- **Automatic tabs** for workbenches the layout does not know, such as addons, made from their own toolbars.
- **Focused groups:** each group shows its one or two most used (pinned) commands; the others are in the menu behind the group title (*Modify ▾*). A group without pinned commands is one button with a menu. Optionally the other commands show too whenever there is room.
- **Fits any window:** groups shrink step by step (large → medium → small → one button with a menu), less important ones first; tabs that do not fit go into a » menu.
- **Auto-hide** (optional): the ribbon collapses to its tab row and opens as a popup when you rest the mouse on a tab or click it.
- **Quick access** to new, open, save, undo and redo; the **main menu** (☰) still has all of FreeCAD's menus; selection filter, workbench selector and a shortcut overview (?).
- **Helpful details:** the tooltip of Undo and Redo names the step (for example *Pocket*), Save shows a dot while there are unsaved changes, What's This (Shift+F1) works on every ribbon command.

## Command search

<img src="images/dark_search_zoom.png" alt="Command search with results for “pattern”" width="720">

- `Ctrl+F` or the field at the top right finds **every FreeCAD command** by name, also those that are not in the ribbon.
- Each result shows **where it lives** (*Solid › Pattern*), so next time you find it without searching.
- Commands that can run right now come first, those of the current tab at the top; the others follow under *Not available right now* and open their tab when clicked.

## Ring menu

<img src="images/dark_ring_zoom.png" alt="Ring menu for a selected face" width="620">

- `Shift+Space` (optionally a side mouse button) opens a ring of icons **at the mouse cursor**; the center names the button under the mouse.
- It shows **what fits your selection**: nothing selected, a face, an edge, a vertex, a sketch, several sketches, a body, a feature, an object; and different commands while you edit a sketch.
- **Rings per workbench:** Part Design, Part, Draft and Assembly have their own rings. Every other workbench, including addons, gets a ring made from its toolbars when nothing or an object is selected; faces, edges and vertices get the general rings.
- **Fast:** hold the shortcut, point at a button, release the key. Or click a button; released elsewhere, the ring stays open.
- **Second level:** buttons with three dots open a fan on an outer circle. A click on the center or on empty space, `Esc` or `Backspace` close the fan, or the ring if no fan is open; a click outside closes everything.
- Near a screen edge the ring moves inwards, so every fan fits on the screen.
- Only the side buttons (back/forward) can open it with the mouse: depending on the navigation style, the right and middle buttons already rotate, pan or open the context menu.

## Errors in plain words

After a failed recompute a pill at the top of the 3D view names **the feature that caused it**, says **why, in plain words**, and offers **the button that fixes it**. Every fix is one undo step: `Ctrl+Z` takes it back.

### Fillets and chamfers: the largest size that fits

![The corner radius set to 30 mm in the parameter card: “Too large for its edges · works up to 24 mm”, a click on “Use 24 mm” fixes it; the same for the countersink of the holes](images/fillet_fix.gif)

- A fillet or chamfer that is too large for its edges gets **the largest size that still works** on the edges you picked, rounded down to a friendly value (*works up to 24 mm*). *Use 24 mm* sets it.
- If a parameter drives the size (*Parameters.Corner*, a spreadsheet alias), *Use* changes **the parameter**, not the fillet: the formula stays, and everything else that uses the parameter follows. The tooltip says which parameter it sets. A size computed by a longer formula, or an alias cell holding a formula, gets the value shown but no button.
- Works for Part Design fillets and equal-distance chamfers, and for Part fillets and chamfers with one size for all edges; on edges, not faces. The search takes at most 0.6 s; on a very heavy part FreeCAD can pause briefly.

### The fix, computed

<img src="images/error_fixes.gif" alt="Close the gap of an open sketch; use the property a formula probably meant; reverse a pocket that cuts into the air" width="720">

| Problem | What the pill shows | Button |
|---|---|---|
| Sketch not closed | open ends marked red in the 3D view, their count, the widest gap | *Close gap* adds coincident constraints when every open end has a partner nearby (up to a tenth of the sketch size) |
| Formula names something that does not exist | the property and the unknown name | *Use Thickness* puts the closest existing name into the formula |
| Pad, pocket, revolution or groove at the end of a body that changes nothing (cut into the air) | *Changes nothing: probably points the wrong way*, although FreeCAD says nothing | *Reverse direction* tries the other direction and keeps it only if the feature then changes the part |
| Error right after a change | the change (*after “Change Radius”*) | *Undo* |
| Conflicting or redundant sketch constraints | the constraints by type and value | *Edit sketch* opens the sketch with them selected; *Remove redundant* lets the sketcher remove the redundant ones |
| Lost reference (also assembly joints) | the edge or face that no longer exists | *Choose new reference* opens the feature, or the attachment editor |
| Spreadsheet cells with errors | the first cell and the reason (the tooltip lists all) | *Go to B1* opens the sheet at that cell; a misspelt name gets *Use width* with the closest alias, property or object |
| A second, separate solid in a body that does not allow several (files from before FreeCAD 1.0) | *The result falls apart into several solids* | *Allow several solids* turns on the body's *Allow Compound* |
| Link into a file that was moved or renamed | the file | *Find file…* asks for it and links the same object in it again |
| Missing input (a cut without tool, an array whose base was deleted) | the empty property | *Show*, *Edit* |

Also explained in plain words: in Part a size of zero, an offset that is too large, loft sections that do not fit, a sweep without path, a revolution through the axis, a fillet without edges; in Part Design a length or angle of zero, an axis or direction that does not fit the sketch, a hole sketch without centers, a counterbore deeper than its hole, *Up to face* without a face, a taper angle that is too steep, and most other messages of Part Design's features. Errors are recognized in Part Design, Sketcher, Part, Draft, Spreadsheet and Assembly, in English and German.

**Also while editing:** when a feature's dialog cannot apply its values (a pad of length zero, say), the pill says why in plain words instead of FreeCAD's popup, while the dialog stays open. In edit it shows text only. Other errors FreeCAD reports, from a macro for example, appear in the pill as well, as FreeCAD writes them, and go after a few seconds.

### Cause, not chaos

![A failed fillet named as the cause: “works up to 24.00 mm”, Use 24.00 mm, Edit and Show, two follow-up errors; red frame in the model tree](images/dark_errors_zoom.png)

- **Cause and follow-up errors apart:** everything that fails only because of the cause is counted (*2 follow-up errors*, the tooltip lists them) instead of shown as problems of its own. In the model tree the cause gets a red frame, the follow-ups a dashed one.
- **Without a known fix:** *Edit sketch* opens the sketch of the feature, *Edit* opens the feature, *Show* selects it in the tree.
- Several causes are stepped through with ‹ ›; × hides the pill until the problems change; a clean recompute removes it; while something is in edit it shows only the problem of what is edited. A second, independent error further down shows once the first one is fixed. Messages Nyro UI does not know are shown as FreeCAD writes them.
- To try them all, run `tools/error_zoo.py` from a clone of the repository as a macro: it opens documents full of errors.

## Model tree

<img src="images/dark_rollback.png" alt="Rollback line in the model tree" width="460"> <img src="images/dark_tree_search.png" alt="Search field above the model tree" width="420">

- **Feature preview:** point at a feature in the tree and, after a moment, the 3D view shows what it does: the material it added in green, the material it actually removed in red (only what it cuts away, not the part of the tool in the air), all copies of a pattern, a sketch or datum in the accent color. Inside the part the preview still shows faintly, through the model. Moving on to the next row shows the next one at once. Select a single feature and its preview stays while you rotate the model. A feature that changes nothing (suppressed, or cutting only air) says so in a pill, so dead features are easy to find. Not shown while something is in edit or isolated; nothing in the file changes.
- **Rollback:** a line below the last feature of every Part Design body. Drag the handle at its left end (below the body's chevron) to another gap to go back in the history; features after it fade out. Drag it down again to bring them back. Undo works as usual.
- **Clear structure:** every item in a quiet frame, the active body marked with an accent bar, the object being edited with a dashed frame, failed features framed red.
- **Search above the tree** (optional, for large models): type part of a name; matches get an amber frame and their folders open. Enter or ↓ selects the next match, Shift+Enter or ↑ the previous one, Esc clears the field.

## 3D view

- **Measures of the selection** in a pill below the model: length of an edge; diameter and radius of a circle or hole; radius, length and angle of an arc; area of a face; distance of two points (with ΔX ΔY ΔZ); angle of two straight edges or planar faces, and their distance if parallel; the minimum distance of two other elements; total length or area of several; size and volume of whole objects. Values use FreeCAD's unit settings; a click copies one. Hidden while something is in edit.

<img src="images/dark_selection_info.png" alt="A hole edge selected, its diameter and radius below the model" width="620">

- **Parameters** in the card (**ƒx**): the variables of every variable set, the named cells of every spreadsheet and the named dimensions of every sketch of the document (give a dimension a name in the sketcher's dimension dialog). Click a value to change it: Enter applies and recomputes as one undo step, Esc cancels, `=Thickness * 2` makes an expression, ↑/↓ change a number by one (Shift: ten). The tooltip shows where a parameter is used, unused ones are dimmed. *+ Parameter* adds a length, angle, number or yes/no value, usable in any field as `=Name`; the context menu selects the objects that use a parameter, copies a reference or removes an unused one. Reference dimensions are shown but not edited; a value the sketch cannot take is taken back with a message.

<img src="images/dark_parameters.png" alt="The Parameters page: Corner, Spare and Thickness, Thickness being edited, and the named sketch dimensions HoleLeft and HoleRight" width="620">

- **Isolate** (`Shift+I`, also in the ring menu and the search) shows only what you selected: a body or object alone; a face or edge highlighted with its body see-through, to reach a bore or channel inside; a feature with its body see-through and the volume it adds (green) or removes (red); a sketch with its body see-through. A pill names what is isolated; `Shift+I` again, *Show all* or `Esc` bring everything back exactly as it was. Nothing is saved into the file: saving, exports and colors stay untouched.

<img src="images/dark_isolate.png" alt="The Pocket isolated: the body see-through, the two holes it cuts drawn in red, the pill “Isolated Pocket · Show all” below the model" width="720">

- **Double-click a face** of a Part Design body to edit the feature that made it, for example the Pocket of a hole or the Fillet of a rounded edge.

## Open in slicer

<img src="images/dark_slicer.png" alt="The Open in slicer card: Body as what is sent, PrusaSlicer, OrcaSlicer, Bambu Studio and UltiMaker Cura as tiles, format 3MF, the button Open in PrusaSlicer" width="560">

- **One step to 3D printing:** *Open in slicer* (Solid tab → Export, the ring menu or the search) opens the selected bodies, or all visible solids, in your slicer. It sends what you see, also changes that are not saved yet; with isolation on, only the isolated objects.
- A small card shows what is sent, your slicers as tiles and the format (3MF, STL, STEP, OBJ or AMF); the button names the target (*Open in PrusaSlicer*). Slicer and format are remembered.
- PrusaSlicer, OrcaSlicer, Bambu Studio, UltiMaker Cura, SuperSlicer and ElegooSlicer are found automatically; *Add slicer* takes any other program.
- Works with Nyro UI switched off too. Settings in Preferences → Nyro UI → Slicer, where you can also hide the command.

## Make it yours

![The ribbon in edit mode](images/dark_ribbon_edit.png)

- **Edit the ribbon in place:** right-click the ribbon → *Customize ribbon…*. Drag commands between groups and tabs, pin or unpin them, add commands from a library, create groups, hide tabs and groups. Nothing is saved before *Done*.
- **Edit one group:** right-click a command, also in a group menu, → *Edit group…*. The group lifts out of the dimmed window with its menu open below it; drag commands into the order you want, between ribbon and menu.

<img src="images/dark_edit_group.png" alt="Editing only the Modify group, the rest dimmed">

- **Change a ring on the spot:** right-click a button of the open ring → *Replace…* or *Remove*; right-click a free place → *Add command here…*. The ring opens again with the change.
- **Edit all ring menus:** Preferences → Nyro UI → Ring menu → *Edit ring menus…*. Every workbench and situation (*Face selected*, *Sketch selected*…) with its ring; add, move and group commands, add special cases. Workbenches you add later, including addons, get a ring made from their toolbars automatically.

![The ring editor](images/dark_ring_editor.png)

- **Your own icons:** an SVG named after a command (`PartDesign_Pad.svg`) replaces its icon in the ribbon.
- **Shortcuts** for switching, search, ring menu and isolate, checked for conflicts.

How each editor works in detail: [User guide](user-guide.md#ribbon-editor).

## Safety and setup

- **Switch on and off at any time** with `Ctrl+Shift+U`, without a restart; the classic interface comes back exactly as it was. *Restore original interface* in the Tools menu always works. Before FreeCAD closes, Nyro UI restores the original interface, so FreeCAD never stores a Nyro UI layout as its own.
- **Your models are yours:** Nyro UI changes only the interface; a model changes only when you click a fix or edit a parameter, each as one undo step.
- **Profile:** export the whole setup (settings, ribbon, ring menus, shortcuts) as one `.nyroui` file and import it elsewhere, choosing what to take over. *Reset everything* returns to the defaults.
- **Copy diagnostics** (Tools → Nyro UI) puts versions and settings on the clipboard for a bug report; no paths, no personal data.
- **English and German.**
