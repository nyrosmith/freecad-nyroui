# User guide

← [Back to README](../README.md) · What Nyro UI can do at a glance: [All features](features.md)

## Everyday use

| Action | How |
|---|---|
| Switch between Nyro UI and the original interface | `Ctrl+Shift+U` or Tools → Nyro UI → Toggle Nyro UI |
| Search a command | `Ctrl+F` or the search field at the top right |
| Open the ring menu | `Shift+Space` (optionally also a mouse side button) |
| Show the shortcuts | ? at the top right (also shown when Nyro UI is turned on for the first time) |
| Arrange the commands of a group (ribbon or group menu, order) | right click on a command, also in the menu behind the group title → *Edit group…* |
| Customize the ribbon | right click in the ribbon → Customize ribbon…, or Tools → Nyro UI → Customize ribbon… |
| Settings | gear icon at the top right, Tools → Nyro UI → Nyro UI settings… or Edit → Preferences → Nyro UI; right click in the ribbon → Ribbon settings… opens the ribbon page directly |
| Edit the ring menus | Preferences → Nyro UI → Ring menu → Edit ring menus… |
| Fix a failed recompute | the pill at the top of the 3D view names the cause; click its blue button (*Use 24 mm*, *Close gap*…) or *Edit* / *Show*, see [When a recompute fails](#when-a-recompute-fails) |
| Measure something | select it; the values appear below the model, a click copies one |
| Change a parameter | card on the right → ƒx, click the value |
| Report a problem | Tools → Nyro UI → Copy diagnostics, then paste it into the [issue](https://github.com/nyrosmith/freecad-nyroui/issues) |
| Recovery | Tools → Nyro UI → Restore original interface |

The last used mode is kept across restarts. Before FreeCAD closes, Nyro UI restores the original interface, so FreeCAD never stores a Nyro UI layout as its own.

## The interface

- **Ribbon with task-oriented tabs** (Solid, Sketch, Primitives, Assembly, Drawing, Inspect, Surface) instead of the classic toolbars. A tab can combine commands from several workbenches; its tooltip describes what it contains.
- **Context tab:** while a sketch is being edited, the tab *Edit Sketch* appears. The other tabs are locked until the edit is finished.
- **Automatic tabs** for workbenches the layout does not cover (for example addons), built from their own toolbars.
- **Focused groups:** each group shows only its most used commands (pinned); the others are in the menu behind the group title (for example *Add ▾*). A group without pinned commands is a single button with a menu. In the preferences, the other commands can also be shown whenever there is room.
- **Fits any window width:** when a page does not fit, groups shrink step by step (large → medium → small → one button with a menu), less important groups first. Tabs that do not fit go into the » menu.
- **Context menu:** a right click on a command offers *Edit group…*; in a group menu, the menu stays open with the entry highlighted. *Edit group…* edits this group in place: the window is dimmed, the group is framed and its menu is shown open below it. Drag commands within the group, within the menu or between both; a click on a command sets its size, moves it or removes it from the group; *+ Command* opens the command library. *Undo*, *Cancel* (Esc) and *Done* (Enter) are at the bottom of the menu; nothing is saved before *Done*. The context menu also opens *Customize ribbon…* (the whole layout) and *Ribbon settings…*.
- **Command search** finds every FreeCAD command, including commands that are not in the ribbon, and shows the tab and group where it is located. Commands that can run now come first, those of the current tab at the top; commands that are not available right now are listed below them and open their tab when clicked.
- **Recompute errors explained** in a pill at the top of the 3D view, with the button that fixes them: see [When a recompute fails](#when-a-recompute-fails). To try them all, run `tools/error_zoo.py` from a clone of the repository as a macro: it opens documents full of errors.
- **Measures of the selection** below the model: one edge (length; circle: diameter and radius; arc: radius, length and angle), one face (area; diameter of a hole or round face), two vertices (distance and ΔX ΔY ΔZ), two straight edges or two planar faces (angle, distance if parallel), two other elements (minimum distance), several edges or faces (total length or area), whole objects (size of the bounding box and volume). Values use FreeCAD's unit settings; a click copies one. Hidden while something is in edit.
- **Double-click on a face** of a PartDesign body in the 3D view opens the feature that created it, e.g. the Pocket for the wall of a hole or the Fillet for a rounded edge.
- **Rollback in the model tree**: a line below a PartDesign body's tip feature marks the end of its history. Drag the handle at its left end (below the body's chevron) to another gap to move the tip there (undo as usual); features after the tip are shown faded.
- **Search above the model tree** (off by default; General page, *Search field above the model tree*): type part of a name; matches get an amber frame and their folders open. Enter or ↓ selects the next match, Shift+Enter or ↑ the previous one, Esc clears the field.
- **Undo, Redo and Save** in the quick access: the tooltip of Undo and Redo names the step; Save shows a dot while the document has unsaved changes.
- **Overlay panels** (FreeCAD's own overlay mode): the model tree floats over the 3D view on the left; on the right, one card shows **Data**, **View** (the two pages of the property view), **ƒx** (parameters) or **Tasks**. When a task starts (for example Pad), the card switches to Tasks and back when it ends. With nothing selected, the card shrinks to its buttons and a short hint, so the model stays visible. Drag the card's left edge to change its width; Nyro UI keeps it. The tree is at most 300 px wide (narrower if you made it so); its scroll bar appears while it scrolls.
- **Parameters** (card on the right → **ƒx**, overlay only): the variables of every variable set, the named (aliased) cells of every spreadsheet and the named dimensions of every sketch of the active document. A dimension gets its name in the sketcher's dimension dialog (*Name*); reference dimensions are shown but not edited, and a value the sketch cannot take is taken back with a message. Click a value to edit it: Enter applies and recomputes as one undo step, Esc cancels, `=Thickness * 2` sets an expression (shown with ƒ), ↑/↓ change a number by one (Shift: ten). The tooltip lists where a parameter is used; unused ones are dimmed. *+ Parameter* adds a length, angle, number or yes/no value to the document's variable set (created if there is none); the context menu selects the objects that use a parameter, copies a reference for a field or removes an unused one. A filter appears from ten parameters on.
- **Light and dark theme** for the whole interface, built on FreeCAD's theme system. Automatic mode follows the selected FreeCAD theme; *Off* keeps the FreeCAD theme.
- **Quick access** (new, open, save, undo, redo), **main menu** (☰, contains FreeCAD's original menus), **selection filter**, **workbench selector** and a **shortcut overview** (?).
- **Auto-hide:** the ribbon can collapse to its tab row; resting the mouse on the tab row or clicking a tab opens the page as a popup.

## When a recompute fails

1. A **pill** (a bar at the top of the 3D view) appears. It names the feature that **caused** the error and says why in plain words.
2. If Nyro UI knows a fix, the pill offers it as a **blue button** (*Use 24 mm*, *Close gap*…). Every fix is one undo step: `Ctrl+Z` takes it back.
3. Otherwise *Edit sketch* opens the sketch of the feature, *Edit* opens the feature, *Show* selects it in the tree.

Features that fail only because of the cause are counted as follow-up errors (the tooltip lists them); in the model tree the cause has a red frame, follow-up errors a dashed one. With several causes, ‹ › steps through them; × hides the pill until the problems change; it disappears after a clean recompute and while something is in edit. Messages Nyro UI does not recognize are shown as FreeCAD writes them. The pill can be switched off in the settings (3D view → *Explain recompute errors*).

| Problem | What the pill shows | Button |
|---|---|---|
| Fillet or chamfer too large | the largest size that works on its edges, rounded down to two digits | *Use …* sets it; if a parameter or spreadsheet alias drives the size, the parameter is set and the formula stays (a longer formula, or an alias cell holding a formula: the size is shown, no button) |
| Sketch not closed | open ends marked red in the 3D view, their count, the widest gap | *Close gap* adds coincident constraints when every open end has a partner nearby (up to a tenth of the sketch size) |
| Formula names something that does not exist | the property and the unknown name | *Use …* puts the closest existing name into the formula |
| Pad, pocket, revolution or groove at the end of a body that changes nothing | *Changes nothing: probably points the wrong way* | *Reverse direction* tries the other direction and keeps it only if the feature then changes the part |
| Error right after a change | the change (*after “Change Radius”*) | *Undo* |
| Conflicting or redundant sketch constraints | the constraints by type and value | *Edit sketch* opens the sketch with them selected; *Remove redundant* lets the sketcher remove the redundant ones |
| Lost reference (also assembly joints) | the edge or face that no longer exists | *Choose new reference* opens the feature, or the attachment editor |
| Spreadsheet cells with errors | the first cell and the reason (the tooltip lists all) | *Go to …* opens the sheet at that cell; a misspelt name gets *Use …* with the closest alias, property or object |
| A second, separate solid in a body that does not allow several (files from before FreeCAD 1.0) | *The result falls apart into several solids* | *Allow several solids* turns on the body's *Allow Compound* |
| Link (`App::Link`) into a file that was moved or renamed | the file | *Find file…* asks for it and links the same object in it again |
| Missing input (no tool, no profile, the base of an array deleted) | the empty property | *Show*, *Edit* |

Also explained in plain words: in Part a size of zero, an offset that is too large, loft sections that do not fit, a sweep without path, a revolution through the axis, a fillet without edges; in Part Design a revolution axis crossing the sketch, a hole sketch without centers, *Up to face* without a face.

**Limits:** the largest fillet size is searched only for fillets and equal-distance chamfers with one size (Part: the same size on all edges), on edges (not faces), within 0.6 s; on a very heavy part the search can pause FreeCAD briefly. A second, independent error further down is shown once the first one is fixed.

## Ring menu

The ring menu opens at the mouse position with the commands that fit the situation: sketch editing, what is selected (sketch, body, feature, face, edge, vertex, object) and the active workbench. Part Design, Part, Draft and Assembly have rings of their own. A workbench without rings of its own, for example an addon, gets a ring made from its toolbars when nothing or an object is selected; faces, edges and vertices get the general rings.

- The commands are round icon buttons close to the mouse; the center shows the name of the button under the mouse.
- Click a button to run it. Faster: hold the shortcut, point at a button and release the key. Released anywhere else, the menu stays open.
- Buttons with three dots on their outer side have a second level: a click opens it as a fan on an outer circle. A click on the center or on empty space, `Esc` or `Backspace` close the fan, or the menu if no fan is open; a click outside closes the whole menu.
- Near a screen edge the menu moves inwards, so every fan fits on the screen.
- **Right click to change the ring:** on a button, *Replace…* picks another command (the list shows the commands that fit this ring, with a search field) and *Remove* takes it out; on a free place (small dot), *Add command here…*. The change is saved at once and the ring opens again showing it. It applies to the ring that opened, which the first line of the menu names; an automatic ring of a workbench first becomes an own ring, together with the workbench's other automatic ring. A command can be in a ring more than once. *Edit ring menus…* opens the ring editor.
- Only the side buttons (back/forward) can be used as mouse button: depending on the navigation style, the right and middle buttons already rotate, pan or open the context menu.

## Configuration

Edit → Preferences → Nyro UI (or the gear at the top right of the ribbon) has three pages:

**General**

- Turn Nyro UI on or off
- Theme: automatic, dark, light or off; overlay panels on or off; the Parameters page in the card
- 3D view: measures of the selection, explained recompute errors (all on by default)
- Model tree: framed items, search field above the tree
- All shortcuts: switching interfaces, command search, ring menu (checked for conflicts)
- Profile: export and import the whole setup (settings, ribbon layout, ring menus, shortcuts) as one `.nyroui` file, e.g. for another computer; on import you choose which parts to take over. *Reset everything…* returns all of it to the defaults
- Recovery: restore the original interface; *Copy diagnostics* for bug reports

**Ribbon**

- Default button size, button labels, unpinned commands when there is room, auto-hide
- **Edit ribbon…** (also *Customize ribbon…* in the ribbon's context menu and Tools → Nyro UI) switches the ribbon itself into edit mode:
  - a bar above the ribbon offers *Add commands…*, *Undo*, *Reset to default*, *Cancel* and *Done*; nothing is saved before *Done*
  - every group shows all its commands; the ones only in the group menu are dimmed behind a dashed line. Drag commands to reorder them, move them to another group or across the line to pin or unpin them; drag a group by its title to move it
  - click a command for size, pinned and remove; a group for name, size, hide and delete (own groups); the current tab for size, hide and order
  - **+** at the end of a group opens the command library: drag commands into any group or double-click to add them; **+ Group** adds a group
  - hidden tabs and groups stay visible (dimmed) while editing, context tabs such as *Edit Sketch* appear as tabs
- Reset to default

**Ring menu**

- Mouse button, **Edit ring menus…** (opens the ring editor, see below), reset. The shortcut is shown here and changed on the General page.

### Ring editor

![The ring editor](images/dark_ring_editor.png)

**Left: when a ring appears.** The tree has three levels:

1. **Workbench:** *Every workbench* first, then the workbenches with rings of their own and the active one. *+ Workbench…* adds another one (it is loaded, which can take a moment).
2. **Situation:** *Nothing selected*, *Face selected*, *Edge selected*, *Vertex selected*, *Object selected*, plus *Editing a sketch* and catch-alls such as *Any selection* where they exist.
3. **Special case:** a narrower case of its situation, such as *Sketch selected (1)* (exactly one sketch) or *Body active*.

The position is the condition: you never set conditions on the right. A dot (•) marks what you are doing in FreeCAD right now.

A **grey entry** has no ring of its own; the arrow says which ring opens there instead (*→ Every workbench*, *→ automatic*). Select it to see that ring, then *Own ring for this situation* to start one: from a copy of the ring shown, from the tools of the workbench, or empty. *Go to that ring* edits the ring that opens there now.

**+ Special case** (on a situation) asks only what the position does not say: the object type (Sketch, Body, Feature, 2D profile or another FreeCAD type, also taken from the current selection), how many (any, exactly one, two or more) and, in Part Design, whether a body must be active. It is placed so that it is checked before its situation's ring. A ring that can never open, because another one is checked first, is marked with ⚠ and the reason.

**Remove** deletes the selected ring; a ring that is used by several workbenches (like *Sketch selected* in Part Design and Sketcher) is only taken out of the workbench you are in. A situation whose ring you remove shows the ring that opens there instead.

**Right: the ring.** Click a button to select it, then ✎ edits and ✕ removes it; *+* on a free place adds a command or a group (a fan with a name and icon of your choice). Drag buttons to move them: onto a free place, onto another button to swap, in and out of a fan. The commands offered fit the ring: standard commands plus those of its workbench, or of the Sketcher while editing a sketch; a command that does not fit (from an older layout) is marked with “!”. The ring has eight fixed places, so a button keeps its place when others are removed.

Every change can be undone; nothing is saved before *OK*.

The ribbon and the ring menus are JSON files. The default files are in `freecad/NyroUI/resources/layout/` (`ribbon.json`, `ringmenu.json`) and are never changed. Your changes are stored under the same name in the folder `NyroUI` of FreeCAD's user data folder.

### Custom icons

An SVG file named after a command ID (for example `PartDesign_Pad.svg`) in the folder `NyroUI/icons` of the user data folder replaces the FreeCAD icon in the ribbon. Icons drawn with `currentColor` take the text color of the theme.

## Known limitations

- Toolbars that addons add to workbenches with a fixed tab (for example PartDesign) do not appear in the ribbon automatically. They are available through the main menu and can be added with *Customize ribbon…*.
- Automatic tabs cannot be edited: they are built from the workbench's toolbars and are not part of the layout.
- Dialogs of other addons with hard-coded colors can look out of place in the dark theme.
- Third-party addons such as SheetMetal or Fasteners are not tested yet; automatic tabs are tested with Draft and Mesh.
- Tested on Linux. Windows and macOS are not tested yet.
