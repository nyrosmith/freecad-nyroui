# Changelog

## 1.6.0 – 2026-12-13

- Isolate: shows only the selection; faces and features are shown with their body see-through
- Open in slicer: exports the selection and opens it in a slicer, a card with slicer tiles and the format to use, a *Slicer* preferences page; respects isolation; the commands can be hidden
- More features that change nothing are explained: anywhere in a body, patterns whose copies miss the part, fillets or chamfers without edges, cuts without a base
- Ring menu: tools of a workbench that do not fit on its automatic ring go into a *More* fan instead of being left out
- Fixed: ribbon group titles were clipped when a tab is crowded; they are now shortened with "…"
- Fixed: toolbars were lost after a workbench switch
- Fixed: the theme marked open documents as modified
- Fixed: pills over the 3D view were deleted together with their view
- Fixed: a hidden sketch stayed hidden in isolation
- Fixed: commands with a formatted tooltip and no status tip had no description in search and tooltips (an error was raised)

## 1.5.2 – 2026-12-13

- Fixed: a lost reference was named with FreeCAD's internal marker ("?Edge14"); it now reads "Edge 14 of Pocket"
- Fixed: an empty body (e.g. a boolean without bodies) was explained as a sketch without a closed shape
- More errors explained: taper angle too steep, sketch attached to an edge, open profile extruded as a solid, loft sections that do not match, mirror without plane, fusion of one shape, draft angle too large

## 1.5.1 – 2026-12-13

- Fixed: the shortcut panel, the preferences and the profile export showed Nyro UI's shortcuts as empty although they worked
- Fixed: a shortcut changed in the preferences took effect only after a restart

## 1.5.0 – 2026-12-13

- Recompute errors explained: after a failed recompute a pill at the top of the 3D view names the feature that caused it, says why in plain words and offers the fix; features that fail only because of it are counted as follow-up errors, in the model tree the cause is framed red and the follow-ups dashed
- Fillet or chamfer too large: the pill shows the largest size that works for its edges, *Use …* sets it; if a parameter or spreadsheet alias drives the size, the parameter is set and the formula stays
- More one-click fixes: *Close gap* for a sketch that is not closed (open ends marked red in the 3D view), *Use Thickness* for a typo in a formula, *Reverse direction* for a pad or pocket that changes nothing, *Undo* for an error right after a change, *Remove redundant* for sketch constraints, *Choose new reference* for a lost edge or face (also assembly joints), *Go to B1* and *Use width* for spreadsheet cells, *Allow several solids*, *Find file…* for a link into a moved file
- Errors of Part, Draft, Spreadsheet and Assembly explained too; `tools/error_zoo.py` opens documents full of errors to try it
- Measures of the selection: length, diameter, area, distance, angle or size of the selection below the model, a click copies a value
- Parameter card (*ƒx* in the card on the right): variables, spreadsheet aliases and named sketch dimensions of the document, edited in place; `=` makes an expression, the tooltip shows where a parameter is used, *+ Parameter* adds one
- Ribbon: *Edit group…* in the context menu edits a group in place, with its menu open below it; a group menu stays open while its context menu is shown
- Ring menu: right-click a button of the open ring to replace or remove its command, or a free place to add one
- Documentation: errors as the highlight, new GIFs (fillet fix, error fixes, demo) and screenshots, user guide section *When a recompute fails*

## 1.4.1 – 2026-12-12

- Fixed: the preferences reported the shortcut to switch interfaces as already used by the Nyro UI submenu
- Fixed: a shortcut conflict hint in the preferences overlapped the rows below it
- Fixed: the hint of the empty card ("Select an object to see its properties.") was cut off in longer languages

## 1.4.0 – 2026-12-12

- Ring menu: rings follow what is selected: object type, number of selected objects and whether a body is active (e.g. one sketch selected → Pad, Pocket, Revolution, …)
- Ring menu: rings of their own for Part Design, Part, Draft and Assembly; a workbench without rings, for example an addon, gets a ring made from its toolbars
- Ring menu: compact ring of icons, click to run, second level as a fan; defaults for makers (export, section cut, construction mode in the sketch ring)
- Ring menu opens only while a 3D view is the active tab
- Fixed: ring menu and command search did nothing while a sketch was being edited
- Ring editor (Preferences → Nyro UI → Ring menu → *Edit ring menus…*): a tree workbench › situation › special case shows when each ring appears and which ring opens where there is none of its own; the ring itself is edited on the right (fixed places, fans, custom nodes with name and icon); undo, nothing saved before OK
- Model tree: optional search field above the tree (General page); matches are framed and their folders open
- Ribbon: the tooltip of Undo and Redo names the step; Save shows a dot while there are unsaved changes; What's This works on ribbon commands; tooltips no longer repeat the command name
- *Copy diagnostics* (Tools → Nyro UI and General page) puts versions and settings on the clipboard for bug reports
- Documentation: new README with highlights and "Make it yours", page *All features*, new screenshots and demo

## 1.3.0 – 2026-12-12

- Tools menu: one *Nyro UI* submenu instead of six entries (Toggle, Restore original interface, Settings, Customize ribbon, then Ring menu and Search command with their shortcuts)
- Fixed: `Shift+Space` (ring menu) and `Ctrl+F` (command search) did nothing since the Tools submenu change
- Ribbon: defaults for makers. *Edit Sketch* shows its main tools large and the rest with labels; *Solid* gets a large Polar Pattern and the new groups *Parameters* (Variable Set, Spreadsheet) and *Export* (STL, 3MF, STEP, …); Export in quick access; *Surface* tab moved to the end
- Navigation cube: smaller, fainter while the mouse is elsewhere, without the axis cross, and in line with the panel on the right; colors stay FreeCAD's
- Fixed: the ribbon flickered on the first click into the command search

## 1.2.0 – 2026-12-11

- Double-click on a face of a PartDesign body in the 3D view edits the feature that created it (Pad, Pocket, Fillet, ...)
- Fixed: after switching overlay panels in the preferences a few times, the model tree was empty, also with Nyro UI off; FreeCAD's own preferences page stored the panel mode Nyro UI had changed. Nyro UI no longer changes FreeCAD's tree mode parameters (if your FreeCAD now shows tree and properties as separate panels, set *Preferences → General → Tree view mode* back to *Combo View*)
- Model tree: a line below the tip of every PartDesign body marks the end of its history; dragging the handle at its left end to another gap moves the tip (no active body needed), features after the tip are shown faded. Replaces the feature timeline below the 3D view and its setting
- Ribbon: calmer default layout. Each group shows only its one or two most used commands as large buttons with labels; the others are in the menu behind the group title. *Edit Sketch* keeps its drawing and constraint tools visible as icon grids
- Ribbon: commands that are not pinned are no longer shown automatically when there is room; new setting "Also show unpinned commands when there is room" (off by default)
- Ribbon: a group without pinned commands is shown as one button with a menu
- Automatic tabs pin the first two commands of each toolbar (was three)
- Ribbon context menu: pin a command or move it into the group menu (also from within the group menus), *Customize ribbon…*, *Ribbon settings…*
- New command *Customize ribbon…* (also in the Tools menu)
- Settings icon is now a gear (it looked like a brightness switch)
- Preferences split into the pages General, Ribbon and Ring menu (was one page "Nyro UI"); all shortcuts are on General. The ribbon's context menu opens the Ribbon page
- Command search offers only commands that can run now, those of the current tab first; inactive ribbon commands follow in a short block "Not available right now" and open their tab. Commands of *Edit Sketch* appear only while sketching; inactive commands outside the ribbon are left out
- Model tree: each item in a quiet frame sized to its content, hover and selection inside the frame instead of across the row; lines connect items with their parent in the Nyro UI theme. New setting on the General page
- Model tree: the active body or part has an accent bar in FreeCAD's theme accent color, the items inside it a thin accent edge; replaces FreeCAD's green highlight while the tree style is on
- Model tree: the object in edit has a dashed accent frame, selection uses the theme accent, the document is shown as a heading
- Ribbon edit mode replaces the layout editor: "Customize ribbon..." turns the ribbon itself into an editor with drag and drop, options at the clicked element, a command library, undo, cancel and done; from the context menu it starts at the right-clicked group or command
- Profile: export and import the whole setup (settings, ribbon layout, ring menus, shortcuts) as one file, choosing which parts to import; "Reset everything" on the General page. Replaces the ribbon-only import/export
- Settings: short option names with the details in tooltips, overlay in its own group, "Edit ribbon..." as the main button of the ribbon page
- Model tree: wider indentation per level and more space between the chevron and the item, so levels are easier to tell apart and clicks hit the right target
- Ribbon: lighter look in the style of the model tree: smaller icons and labels, no gap between icon and label, translucent hover, theme accent for checked buttons and tabs, a short rule above each group name; large buttons with a menu open it from their label ("New Sketch ▾") instead of a side arrow
- Fixed: the command search's result list could appear at the top left of the screen on the first keystroke
- Fixed: clicking into the search logged "Cannot find icon: Test1"
- Fixed: overlay panels lost their transparent style when a theme addon's overlay stylesheet was missing; the Nyro UI theme now selects FreeCAD's overlay stylesheet while active
- Overlay: the model tree gets the full height on the left and stays transparent when the mouse is over it; FreeCAD's title bar with panel name and buttons no longer appears
- Overlay: tree items float over the model as larger pills on a solid surface, with a small gap to the window edge
- Overlay: properties and tasks share one floating card on the right (rounded, with a gap to the edges and a soft shadow) with the buttons Data, View and Tasks; the card switches to Tasks while a task runs. While Nyro UI is active the property view of FreeCAD's Model panel moves into a panel of its own and back afterwards; the Model panel itself stays, so the tree keeps showing open documents however often Nyro UI is switched on and off
- Overlay: the model tree's scroll bar appears only while it scrolls; the tree overlay is at most 300 px wide, so the bar stays near the items
- Overlay: with nothing selected, the card shrinks to its buttons and a hint instead of showing an empty panel
- Overlay: the card is narrower (320 px), lighter (smaller buttons and corners, the model shows faintly through) and can be resized by dragging its left edge; the width is kept
- Fixed: the property view in the overlay was invisible unless the mouse was over it
- Fixed: the eye in a model tree item did not react; clicks went to FreeCAD's position of the eye, left of where the pill draws it
- Fixed: the model tree stayed outside the window after switching Nyro UI off and on again

## 1.1.0 – 2026-12-08

- Ribbon: a group's title opens the menu of its hidden commands ("Modify ▾") and appears only when commands are hidden
- Ribbon: commands that are not pinned are shown whenever there is room
- Auto-hide ribbon opens when the mouse rests on the tab row and closes when it leaves
- Scroll bars are easier to see, also in the model tree of the overlay
- Fixed: the Nyro UI preferences page showed the Assembly page once Assembly was loaded
- Icon for the Nyro UI group in the preferences

## 1.0.0 – 2026-12-08

First release.

- Ribbon with task-oriented tabs, context tab for sketch editing, automatic tabs for other workbenches
- Command search, ring menu, feature timeline for PartDesign bodies
- Overlay panels, light and dark theme
- Switching to the original interface at any time without a restart
- English and German
