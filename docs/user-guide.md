# User guide

← [Back to README](../README.md) · What each part does: [All features](features.md)

Where to find things, the settings and the editors. What the features do is described in [All features](features.md).

## Where to find what

| Action | How |
|---|---|
| Switch between Nyro UI and the original interface | `Ctrl+Shift+U` or Tools → Nyro UI → Toggle Nyro UI |
| Search a command | `Ctrl+F` or the search field at the top right |
| Open the ring menu | `Shift+Space` (optionally also a mouse side button) |
| Isolate the selection | `Shift+I`, again or `Esc` to show everything |
| Show the shortcuts | ? at the top right (also shown when Nyro UI is turned on for the first time) |
| Fix a failed recompute | the pill at the top of the 3D view: its blue button (*Use 24 mm*, *Close gap*…), or *Edit* / *Show* |
| Measure something | select it; the values appear below the model, a click copies one |
| See what a feature does | point at it in the model tree, or select it |
| Change a parameter | card on the right → ƒx, click the value |
| Open the part in a slicer | Solid tab → Export → Open in slicer |
| Arrange the commands of one group | right click on a command, also in a group menu → *Edit group…* |
| Customize the ribbon | right click in the ribbon → Customize ribbon…, or Tools → Nyro UI → Customize ribbon… |
| Change the open ring | right click on a button or a free place of the ring |
| Edit the ring menus | Preferences → Nyro UI → Ring menu → Edit ring menus… |
| Settings | gear icon at the top right, Tools → Nyro UI → Nyro UI settings… or Edit → Preferences → Nyro UI; right click in the ribbon → Ribbon settings… opens the ribbon page directly |
| Report a problem | Tools → Nyro UI → Copy diagnostics, then paste it into the [issue](https://github.com/nyrosmith/freecad-nyroui/issues) |
| Recovery | Tools → Nyro UI → Restore original interface |

The last used mode is kept across restarts.

## Settings

Edit → Preferences → Nyro UI (or the gear at the top right of the ribbon) has four pages.

**General**

- Turn Nyro UI on or off
- Theme: automatic, dark, light or off; overlay panels on or off; the Parameters page in the card
- 3D view: measures of the selection, explained recompute errors (all on by default)
- Model tree: framed items, search field above the tree, feature preview (on by default)
- All shortcuts: switching interfaces, command search, ring menu, isolate (checked for conflicts)
- Profile: export and import the whole setup (settings, ribbon layout, ring menus, shortcuts) as one `.nyroui` file, e.g. for another computer; on import you choose which parts to take over. *Reset everything…* returns all of it to the defaults
- Recovery: restore the original interface; *Copy diagnostics* for bug reports

**Ribbon**

- Default button size, button labels, unpinned commands when there is room, auto-hide
- *Edit ribbon…* (see [Ribbon editor](#ribbon-editor)), reset to default

**Ring menu**

- Mouse button, *Edit ring menus…* (see [Ring editor](#ring-editor)), reset. The shortcut is shown here and changed on the General page.

**Slicer**

- Show or hide *Open in slicer* in the ribbon, ring menu and search
- Your slicers: found automatically, add any other program, rename or remove one
- Format (3MF, STL, STEP, OBJ, AMF) and the folder for the files; each send overwrites the file of the same name there. Format and slicer are remembered from the last send

## Ribbon editor

*Edit ribbon…* (also *Customize ribbon…* in the ribbon's context menu and Tools → Nyro UI) switches the ribbon itself into edit mode:

- A bar above the ribbon offers *Add commands…*, *Undo*, *Reset to default*, *Cancel* and *Done*; nothing is saved before *Done*.
- Every group shows all its commands; the ones only in the group menu are dimmed behind a dashed line. Drag commands to reorder them, move them to another group or across the line to pin or unpin them; drag a group by its title to move it.
- Click a command for size, pinned and remove; a group for name, size, hide and delete (own groups); the current tab for size, hide and order.
- **+** at the end of a group opens the command library: drag commands into any group or double-click to add them; **+ Group** adds a group.
- Hidden tabs and groups stay visible (dimmed) while editing; context tabs such as *Edit Sketch* appear as tabs.

**One group only:** right click on a command, also in a group menu, → *Edit group…*. The window is dimmed, the group is framed and its menu is shown open below it. Drag commands within the group, within the menu or between both; a click on a command sets its size, moves it or removes it; *+ Command* opens the command library. *Undo*, *Cancel* (Esc) and *Done* (Enter) are at the bottom of the menu.

## Ring editor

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

**Quick changes in the open ring:** right click on a button, *Replace…* picks another command (the list shows the commands that fit this ring, with a search field) and *Remove* takes it out; on a free place (small dot), *Add command here…*. The change is saved at once and the ring opens again showing it. It applies to the ring that opened, which the first line of the menu names; an automatic ring of a workbench first becomes an own ring, together with the workbench's other automatic ring. A command can be in a ring more than once.

## Files and icons

The ribbon and the ring menus are JSON files. The default files are in `freecad/NyroUI/resources/layout/` (`ribbon.json`, `ringmenu.json`) and are never changed. Your changes are stored under the same name in the folder `NyroUI` of FreeCAD's user data folder.

**Custom icons:** an SVG file named after a command ID (for example `PartDesign_Pad.svg`) in the folder `NyroUI/icons` of the user data folder replaces the FreeCAD icon in the ribbon. Icons drawn with `currentColor` take the text color of the theme.

## Known limitations

- Toolbars that addons add to workbenches with a fixed tab (for example PartDesign) do not appear in the ribbon automatically. They are available through the main menu and can be added with *Customize ribbon…*.
- Automatic tabs cannot be edited: they are built from the workbench's toolbars and are not part of the layout.
- Dialogs of other addons with hard-coded colors can look out of place in the dark theme.
- Third-party addons such as SheetMetal or Fasteners are not tested yet; automatic tabs are tested with Draft and Mesh.
- Tested on Linux. Windows and macOS are not tested yet.
