# All features

← [Back to README](../README.md) · How to use them: [User guide](user-guide.md)

Everything Nyro UI adds to FreeCAD, area by area. All of it disappears when you switch Nyro UI off (`Ctrl+Shift+U`), and comes back when you switch it on.

- [Errors in plain words](#errors-in-plain-words)
- [Ribbon](#ribbon)
- [Command search](#command-search)
- [Ring menu](#ring-menu)
- [Model tree](#model-tree)
- [3D view and panels](#3d-view-and-panels)
- [Make it yours](#make-it-yours)
- [Safety and setup](#safety-and-setup)

## Errors in plain words

After a failed recompute a pill at the top of the 3D view names **the feature that caused it**, says **why, in plain words**, and offers **the button that fixes it**.

### Fillets and chamfers: the largest size that fits

![The corner radius set to 30 mm in the parameter card: “Too large for its edges · works up to 24 mm”, a click on “Use 24 mm” fixes it; the same for the countersink of the holes](images/fillet_fix.gif)

- A fillet or chamfer that is too large for its edges gets **the largest size that still works** on the edges you picked, rounded down to a friendly value (*works up to 24 mm*). *Use 24 mm* sets it, as one step you can undo.
- If a parameter drives the size (*Parameters.Corner*, a spreadsheet alias), *Use* changes **the parameter**, not the fillet: the formula stays, and everything else that uses the parameter follows. The tooltip says which parameter it sets. A size computed by a longer formula gets the value shown, but no button.
- Works for Part Design fillets and chamfers (equal distance) and for Part fillets and chamfers with one size for all edges.

### The fix, computed

<img src="images/error_fixes.gif" alt="Close the gap of an open sketch; use the property a formula probably meant; reverse a pocket that cuts into the air" width="720">

- **Sketch not closed:** its open ends are marked red in the 3D view, with the width of the gap; *Close gap* joins ends that are close together.
- **Typo in a formula:** names the property and the unknown name; *Use Thickness* corrects it to the closest match.
- **Pad or pocket that changes nothing** (cut into the air): reported although FreeCAD says nothing, with *Reverse direction*.
- **Error right after a change:** names that change (*after “Change Radius”*) and offers *Undo*.
- **Sketch constraints:** conflicting or redundant constraints are named and selected when the sketch opens; *Remove redundant* removes the redundant ones.
- **Lost reference:** names the missing edge or face (also of an assembly joint); *Choose new reference* opens the feature or the attachment editor.
- **Spreadsheet:** cells with errors are named with the reason, *Go to B1* opens the sheet there; a misspelt name in a cell or formula gets the one it probably meant (*Use width*).
- **Several solids** in a body that does not allow them (files from before FreeCAD 1.0): *Allow several solids*.
- **Moved file:** a link into a file that was moved or renamed names the file, *Find file…* links it again.
- **Missing input** (a cut without tool, an array whose base was deleted): names the empty property.
- Also explained: a size of zero, an empty profile, an axis through the sketch, loft sections that do not fit together, an offset that is too large… in Part Design, Sketcher, Part, Draft, Spreadsheet and Assembly.

### Cause, not chaos

![A failed fillet named as the cause: “works up to 24.00 mm”, Use 24.00 mm, Edit and Show, two follow-up errors; red frame in the model tree](images/dark_errors_zoom.png)

- **One click to fix:** *Edit sketch* opens the sketch to close or repair, *Edit* opens the feature, *Show* selects it in the tree.
- **Cause and follow-up errors apart:** everything that fails only because of it is counted (*2 follow-up errors*, the tooltip lists them) instead of shown as problems of its own. In the model tree the cause gets a red frame, the follow-ups a dashed one.
- Several causes are stepped through with ‹ ›; × hides the pill until something else breaks; a clean recompute removes it. Messages Nyro UI does not know are shown as FreeCAD writes them.

## Ribbon

![The ribbon with the Solid tab](images/dark_ribbon.png)

- **Tabs by task, not by workbench:** Solid, Sketch, Primitives, Assembly, Drawing, Inspect, Surface. One tab can hold commands from several workbenches; the right workbench is loaded when you need it.
- **Edit Sketch tab** while a sketch is open, with the drawing and constraint tools; the other tabs wait until you close the sketch.
- **Automatic tabs** for workbenches the layout does not know, such as addons, made from their own toolbars.
- **Calm groups:** each group shows its one or two most used commands; the others are in the menu behind the group title (*Modify ▾*).
- **Fits any window:** groups shrink step by step, less important ones first; tabs that do not fit go into a » menu. Optionally the ribbon hides itself and opens when you point at a tab.
- **Quick access** to new, open, save, undo and redo; the **main menu** (☰) still has all of FreeCAD's menus; a workbench selector and a shortcut overview (?).
- **Helpful details:** the tooltip of Undo and Redo names the step it undoes or redoes (for example *Pocket*), Save shows a dot while there are unsaved changes, and What's This (Shift+F1) works on every ribbon command.

## Command search

<img src="images/dark_search_zoom.png" alt="Command search with results for “pattern”" width="720">

- `Ctrl+F` or the field at the top right finds **every FreeCAD command** by name, also those that are not in the ribbon.
- Each result shows **where it lives** (*Solid › Pattern*), so next time you find it without searching.
- Commands that can run right now come first; the others follow under *Not available right now* and open their tab when clicked.

## Ring menu

<img src="images/dark_ring_zoom.png" alt="Ring menu for a selected face" width="620">

- `Shift+Space` (optionally a side mouse button) opens a ring of icons **at the mouse cursor**.
- It shows **what fits your selection**: nothing selected, a face, an edge, a vertex, a sketch, several sketches, a body, a feature, an object; and different commands while you edit a sketch.
- **Rings per workbench:** Part Design, Part, Draft and Assembly have their own rings. **Every other workbench, including addons, gets a ring made from its toolbars automatically.**
- **Fast:** hold the shortcut, point at a button, release the key. Buttons with three dots open a second level as a fan.

## Model tree

<img src="images/dark_rollback.png" alt="Rollback line in the model tree" width="460"> <img src="images/dark_tree_search.png" alt="Search field above the model tree" width="420">

- **Rollback:** a line below the last feature of each Part Design body. Drag its handle up to go back in the history; features after it fade out. Drag it down again to bring them back.
- **Double-click a face** in the 3D view to edit the feature that made it, for example the Pocket of a hole or the Fillet of a rounded edge.
- **Clear structure:** every item in a quiet frame, the active body marked with an accent bar, the object being edited with a dashed frame.
- **Search above the tree** (optional, for large models): matches are framed, their folders open, Enter jumps to the next one.

## 3D view and panels

![Nyro UI in the light theme](images/light_overview.png)

- **Light and dark theme** for the whole interface; *automatic* follows FreeCAD's theme.
- **Floating panels:** the model tree on the left and one card on the right with **Data**, **View**, **ƒx** (parameters) and **Tasks**, so the model gets the whole window. The card switches to Tasks while a task runs and shrinks when nothing is selected.
- **Measures of the selection** in a pill below the model: length of an edge, diameter and radius of a circle or hole, area of a face, distance of two points, distance and angle of two faces or edges, total length or area of several, size and volume of a part. Click a value to copy it.

<img src="images/dark_selection_info.png" alt="A hole edge selected, its diameter and radius below the model" width="620">

- **Parameters** page in the card (**ƒx**): all variables of the document's variable sets, the named cells of its spreadsheets and the named dimensions of its sketches (give a dimension a name in the sketcher's dimension dialog). Click a value to change it, Enter applies and recomputes (one undo step); `=Thickness * 2` makes an expression; ↑/↓ change a number by one. The tooltip shows where a parameter is used, unused ones are dimmed. *+ Parameter* adds one, usable in any field as `=Name`.

<img src="images/dark_parameters.png" alt="The Parameters page: Corner, Spare and Thickness, Thickness being edited, and the named sketch dimensions HoleLeft and HoleRight" width="620">

- **Navigation cube** smaller and fainter while you work elsewhere.

## Make it yours

![The ribbon in edit mode](images/dark_ribbon_edit.png)

- **Edit the ribbon in place:** right-click the ribbon → *Customize ribbon…*. Drag commands between groups and tabs, pin or unpin them, add commands from a library, create groups, hide tabs and groups. Undo, Cancel and Done; nothing is saved before *Done*.
- **Edit one group:** right-click a command, also in a group menu, → *Edit group…*. The group stays where it is and lifts out of the dimmed window, framed, with its menu open below it. Drag commands to reorder them and between ribbon and menu; a click sets size or removes one; Undo, Cancel, Done.

<img src="images/dark_edit_group_menu.png" alt="Right click in a group menu: Edit group" width="480">

<img src="images/dark_edit_group.png" alt="Editing only the Modify group, the rest dimmed">

- **Change a ring on the spot:** right-click a button of the open ring → *Replace…* or *Remove*; right-click a free place → *Add command here…*. The command list offers what fits the ring; the ring opens again with the change. A command may appear several times.
- **Edit the ring menus:** Preferences → Nyro UI → Ring menu → *Edit ring menus…*, or *Edit ring menus…* in the right-click menu of the open ring.
  - On the left, a tree: workbench › situation › special case. Where a ring sits says when it appears; grey entries show which ring opens there instead.
  - On the right, the ring itself: click *+* to add a command or a group, drag buttons to move them, ✎ and ✕ to edit and remove.
  - *+ Special case* for narrower cases, such as "exactly one sketch selected" or "only while a body is active".
  - *Own ring for this situation* starts from a copy, from the workbench's tools or empty.

![The ring editor](images/dark_ring_editor.png)

- **Your own icons:** an SVG named after a command (`PartDesign_Pad.svg`) replaces its icon in the ribbon.
- **Shortcuts** for switching, search and ring menu, checked for conflicts.

## Safety and setup

- **Switch on and off at any time** with `Ctrl+Shift+U`, without a restart; the classic interface comes back exactly as it was. *Restore original interface* in the Tools menu always works.
- **Your models are yours:** Nyro UI changes only the interface; a model changes only when you click a fix or edit a parameter, each as one undo step.
- **Profile:** export the whole setup (settings, ribbon, ring menus, shortcuts) as one `.nyroui` file and import it elsewhere, choosing what to take over. *Reset everything* returns to the defaults.
- **Copy diagnostics** (Tools → Nyro UI) puts versions and settings on the clipboard for a bug report; no paths, no personal data.
- **English and German.**
