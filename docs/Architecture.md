# Architecture

Nyro UI is a FreeCAD addon in the namespaced layout (`freecad/NyroUI`). FreeCAD runs `init_gui.py` when the GUI starts.

## Principle

Nyro UI is a layer on top of the FreeCAD interface. Each **component** changes exactly one aspect of the interface and can undo that change exactly. The **mode** (`mode.py`) activates the components in order and deactivates them in reverse order.

```
init_gui.py ──► gui_commands.py (commands, menu entries)
            ──► prefs/page.py   (preferences pages)
            ──► mode.py ──► components/chrome.py
                         ├► components/theme/component.py
                         ├► components/overlay.py
                         ├► components/tree_style.py (+ tree_rollback.py)
                         ├► components/navicube.py
                         ├► components/ribbon/component.py
                         ├► components/ringmenu/component.py
                         ├► components/face_edit.py
                         ├► components/selection_info.py ─┐
                         └► components/error_hints.py ────┴► components/hud.py
                                     │
          all components use ────────┴─► core/* (shared services)
```

Dependencies point downwards only: components use `core`, `core` knows no components. Components do not access the internals of other components.

## Modules

| Module | Responsibility |
|---|---|
| `init_gui.py` | Registers commands, preferences pages and translations; starts the mode once the event loop runs. Errors here never stop FreeCAD from starting. |
| `command_ids.py` | IDs and default shortcuts of the Nyro UI commands, without dependencies (avoids circular imports). |
| `gui_commands.py` | FreeCAD commands `NyroUI_Toggle`, `NyroUI_RestoreOriginal`, `NyroUI_Settings`, `NyroUI_CustomizeRibbon`, `NyroUI_RingMenu`, `NyroUI_Search`, and the group command `NyroUI_Menu` that holds all six; a workbench manipulator adds the group to the Tools menu, where FreeCAD shows it as the submenu *Nyro UI*. Ring menu and search must be in it: FreeCAD creates a command's action, and with it its shortcut, only when the command is in a menu or toolbar. Python group commands know no separators, so a placeholder entry is turned into one once FreeCAD has created the submenu. FreeCAD manages the shortcuts like any command shortcut. |
| `mode.py` | Switching between Nyro UI and the original interface, storing the mode, recovery. Undoes all changes before FreeCAD stores its window state on exit, so a Nyro UI state is never stored as FreeCAD's own. |
| `components/chrome.py` | Hides the menu bar and the classic toolbars and restores their previous visibility exactly. Keeps the shortcuts of hidden menu and toolbar actions working. |
| `components/theme/component.py` | Nyro UI theme through FreeCAD's own mechanism: writes FreeCAD.qss of the running version plus `resources/themes/additions.qss`, and FreeCAD's theme parameter file plus the Nyro UI tokens (`resources/themes/dark.json`, `light.json`) to the user folder and sets them as stylesheet and parameter file. Also applies the colors of FreeCAD's matching preference pack (3D view, sketch, editor) and the Nyro UI 3D background. All changes go through `core/params.py` and are exactly reversible. |
| `components/overlay.py` | Puts the panels into FreeCAD's overlay system (through its parameters `DockWindows/Overlay*/Widgets`): moves the property view of FreeCAD's combined *Model* panel into a panel of its own (`NyroUIPropertyView`, put back on deactivation; FreeCAD's separate property view panel is used as is if the user has one), the tree alone and transparent on the left, property view and tasks on the right, other visible docked panels into the overlay of their dock area. Leaves a small gap between tree and window edge (`Offset1`/`Offset3`). Keeps FreeCAD's overlay title bars hidden and shows the tree's scroll bar only while it scrolls. All parameter changes are restored exactly. |
| `components/panel_card.py` | The right overlay as one card: buttons *Data \| View \| Parameters \| Tasks* on top, one panel visible at a time (the other collapsed in FreeCAD's overlay splitter, the property view's own tab bar hidden; *Parameters* is `parameter_view.py`, laid out over the card while the splitter gets no height). Follows task dialogs through FreeCAD's task panel signal. `OverlayRight/Width` stays at the maximum card width; the card is drawn right-aligned in the user's width (`CardWidth`, changed live by dragging the grip on its left edge) and a mask cuts the rest away. Changing the width parameter instead makes FreeCAD hide, restyle and show all overlay areas, so the tree flickers. With Data or View and nothing selected (selection observer) the card shrinks to header and hint, the splitter gets no height, and a mask on the overlay widget lets the mouse reach the 3D view below the card. A frame widget behind header and panels draws the card: rounded, with a gap to the edges and a soft shadow (FreeCAD already puts its own graphics effect on the splitter). The hint wraps; the compact card is as tall as it needs. |
| `components/parameter_view.py` | The card's page *Parameters* (setting `ParameterCard`): the variables of every variable set and the aliased spreadsheet cells of the active document in a list grouped by source, edited in place through `core/parameters.py`. Observes the document only while the page is shown and rebuilds after the edit in progress. |
| `components/ribbon/group_edit.py` | Editing one group in place. The real page stays; `RibbonPage(editing=group id)` keeps that group at full size without its title menu. A shade over the main window dims everything else, frames group and panel in the accent color with a shadow (short pop-in animation) and turns clicks and drags on the group into edits. Below the group, a panel shows the group menu open (drag source and drop target) with *+ Command*, Undo, Cancel and Done. Works on a copy of the layout; the page is rebuilt after each change. |
| `components/ribbon/model.py` | Data model and validation of the ribbon layout (no Qt), serialization, automatic tabs. |
| `components/ribbon/fit.py` | Pure logic that fits the groups into the available width. |
| `components/ribbon/buttons.py` | Buttons that mirror the state of a FreeCAD action (enabled, checked, tooltip, icon override). |
| `components/ribbon/widgets.py` | Qt widgets: group, page, ribbon bar, tab overflow, auto-hide popup, stylesheet. Draws only, decides nothing. |
| `components/ribbon/search.py` | Search field with result list. Ranking: start of text, start of a word, anywhere in the text, name part of the command ID, tooltip (3+ characters); within the weaker matches commands of the current tab, then of the ribbon come first. Only enabled commands are results; up to three inactive ribbon commands follow as "Not available right now" and open their tab; context-tab commands appear only in their context. Keyboard operation. The ribbon component provides the entries. |
| `components/ribbon/edit_mode.py` | Edit mode: the layout is changed in the ribbon itself. Banner (Undo, Reset, Cancel, Done), edit page with all commands (group-menu ones dimmed behind a divider, hidden elements dimmed, no collapsing), shield that turns clicks into popovers and drags into moves, command library to drag commands in. Works on a copy; the component saves it on Done. |
| `components/ribbon/component.py` | Controls the ribbon: which tabs exist, which one is shown, reaction to workbench changes and edit mode. |
| `components/shortcut_help.py` | Non-modal overview of the Nyro UI shortcuts (reads the shortcuts actually configured); shown once on first activation, otherwise through ?. |
| `components/ringmenu/model.py` | Data model and validation of the ring menus (no Qt): contexts with conditions (edit mode, workbench, kind of selection, object types, count, active body), entries, second level, and the automatic contexts of a workbench built from its toolbars. |
| `components/ringmenu/ring.py` | The radial menu widget: layout, painting, selection by direction, submenus, selection by releasing the key. Window mask for systems without compositing. |
| `prefs/ring_quick_edit.py`, `prefs/ring_catalog.py` | Right click in the open ring: replace, remove or add a command on the ring that opened, saved at once (an automatic ring is first made an own ring with `materialize`, as in the editor). Items are addressed by path, because the change is made on a freshly loaded layout. `ring_catalog` holds what the ring editor and the quick edit share: which commands fit a ring, the popover catalog, `new_id`, `materialize`. |
| `components/ringmenu/component.py` | Picks the matching context, resolves commands to entries, opens the menu through the command `NyroUI_RingMenu` or a mouse side button (application-wide event filter, only active when a side button is chosen). Builds the automatic contexts of the active workbench on first use (cached until the next activation). A right click in the open ring opens the quick edit menu (`prefs/ring_quick_edit.py`, imported on use). |
| `components/hud.py` | A pill over the active 3D view (child of the `Gui::View3DInventor` tab, re-parented when another view becomes active), centred at the top or bottom edge: labels, values that copy on click, buttons, close. Shared by selection info and error hints; holds no state of its own. |
| `components/selection_info.py` | Measures of the selection in a pill at the bottom of the 3D view (setting `SelectionInfo`). Selection observer, updated once the selection settled (120 ms single-shot timer); hidden in edit mode and when the active tab is no 3D view. |
| `components/error_hints.py` | Recompute problems in a pill at the top of the 3D view (setting `ErrorHints`): cause, plain explanation, follow-up count and actions (*Edit sketch*, *Edit*, *Show*), stepping through several causes, × until the problems change. Hidden in edit mode (Gui document observer). |
| `components/face_edit.py` | Double-click on a face in the 3D view edits the PartDesign feature that created it. Event filter on the 3D views' OpenGL widgets (new views on view activation). The creating feature is found by geometry: going back through `BaseFeature`, the first feature whose base does not have the picked point on its boundary. Edit mode, open tasks, empty space and other objects are left to FreeCAD. |
| `components/tree_style.py` | Model tree items in a frame sized to their content, hover and selection drawn inside it. With error hints on, recompute problems from `core/problems.py` are marked: the cause with a red frame, follow-up errors with a dashed one. Wraps FreeCAD's item delegate (FreeCAD still paints icon and text and creates the rename editor); a tree-level stylesheet keeps the view's full-row hover/selection band transparent. Both are put back on deactivation. Setting `TreeStyle`. In the overlay the pills float over the model: larger, further apart and on a solid surface (`FLOATING`); docked they stay quiet (`QUIET`). |
| `components/navicube.py` | Makes FreeCAD's navigation cube less dominant through its own parameters (`Preferences/NaviCube`, applied live by every 3D view): smaller, fainter without the mouse over it, no axis cross; with the overlay and the cube at its default position it is moved in line with the card's right edge. Colors and font stay FreeCAD's. Restored exactly. |
| `components/tree_rollback.py` | Part of the tree style: rollback line below the `Tip` of every PartDesign body (active or not, below the Tip's last visible child), features after it faded by the delegate. The line is drawn by a transparent widget over the viewport, a child of the tree so it does not move when the view scrolls. Reads the history from `Body.Group` (cached, invalidated by a document observer) and matches tree items by document and object label. The handle sits in the body's chevron column, which is free below the body's row (away from the features' chevrons and pills), and drags it; it snaps to the gaps after features and moves the tip with FreeCAD's command `PartDesign_MoveTip` (visibility and undo as in FreeCAD). |
| `prefs/page.py` | Preferences pages *General*, *Ribbon* and *Ring menu* in the group "Nyro UI" (order in `PAGES`, indices in `command_ids.PREFS_PAGE_*` for `Gui.showPreferences`). FreeCAD calls `saveSettings()` of every page; `_apply_later()` then switches the mode or reloads exactly once. Each page keeps its minimum height at the height its layout needs for its width: FreeCAD's scroll area uses only the minimum height, which ignores word-wrapped labels, so rows would overlap. |
| `prefs/ring_editor.py`, `prefs/ring_tree.py`, `prefs/ring_preview.py`, `prefs/ring_popover.py`, `prefs/ring_conditions.py` | Visual ring menu editor. `ring_tree` (no Qt) places each ring in the tree workbench › situation › special case, asks `RingLayout.context_for` on a sample situation which ring opens for a row (so the editor shows what the ring menu does) and computes where a new ring goes in the file. The editor shows the tree and one ring; conditions are only chosen when a ring is created. `ring_preview` is the editable ring (fixed places, fans, custom nodes; read-only for rings shown from elsewhere), `ring_popover` the panels for commands, groups and special cases. |
| `prefs/profile.py` | Export, import and reset of the whole setup. |
| `core/mainwindow.py` | The **only** place that accesses FreeCAD-internal widgets and signals (object names, `workbenchActivated`, `mainWindowClosed`, `taskUpdate`, overlay widgets, title bars and splitters). `PanelWatcher` reports when FreeCAD adds panels to the main window. |
| `core/commands.py` | Resolves command IDs to QActions, loads workbenches on demand, fallback actions, shortcut conflicts. |
| `core/config.py` | Central loading, validation and saving of layout files. |
| `core/measure.py` | Measures of a selection (no widgets): shapes in global coordinates through `Part.getShape` from the top-level selection object; length, diameter, area, distance, angle, bounding box, volume, formatted with FreeCAD's unit schema. Distance and volume are skipped for shapes with more than 2000 faces. |
| `core/problems.py` | Recompute problems of all open documents: the cause is an `Invalid` object none of whose dependencies is invalid, its follow-ups are the objects depending on it (they keep a stale result without being marked). A small table of message patterns gives a plain explanation and the actions; unknown messages keep FreeCAD's text. `Watcher` rescans after recompute, deletion, undo and redo; the model tree reads `state()`. |
| `core/parameters.py` | Parameters of a document: user properties of `App::VarSet`s and aliased cells of spreadsheets; reading, setting from text (value, unit, `=expression`) as one transaction plus recompute, stepping, adding to the first variable set (created if needed), and finding users in the `ExpressionEngine` of all objects. |
| `core/context.py` | Current context: object type in edit mode and kind of selection. Shared by ribbon and ring menu. |
| `core/params.py` | Reversible changes to FreeCAD parameters: remembers the original value or its absence and restores it exactly. |
| `core/settings.py` | Scalar settings in FreeCAD's parameter store. |
| `core/palette.py` | Colors of the active theme; `PaletteWatcher` reports color changes (theme switch) so ribbon and tree style repaint. |
| `core/icons.py` | Icon lookup with overrides and tinting. |
| `core/paths.py`, `core/i18n.py` | Paths and translation. |

## Configuration

Two separate kinds of configuration:

- **Settings** (on/off, theme, sizes, auto-hide, overlay, tree style, ring menu mouse button): FreeCAD parameters under `User parameter:BaseApp/Preferences/Mod/NyroUI` (`core/settings.py`).
- **Layout data** (contents of ribbon and ring menus): one JSON file per section (`core/config.py`). Each section has a default file `resources/layout/<section>.json`, which is never changed, and optionally a complete user copy `<UserAppData>/NyroUI/<section>.json`. Each component provides the validator for its section; an invalid user file leads to a warning and the default layout.

Reset deletes the user copy.

**Profile** (`prefs/profile.py`): settings, both layout sections and the shortcuts of the Nyro UI commands in one JSON file (`format: nyroui-profile`). Not included: on/off and one-time state (`settings.PROFILE_OPTIONS`). A layout section without user changes is exported as `null`, so importing it resets to the bundled default and keeps following its updates. Import validates every section before anything is written; shortcuts already used by other commands are skipped. Open preference pages reload their values afterwards, otherwise OK would save the old ones again.

## Ribbon flow

1. **Tab click** → `ensure_loaded()` initializes the required workbenches. FreeCAD registers commands only then, and there is no API that loads a workbench without activating it, so it is activated briefly and switched back, like FreeCAD's own background loading. Then the workbench of the tab is activated so menus and context menus match. A page is built when it is first shown.
2. **Workbench change by FreeCAD** (signal `workbenchActivated`) → after the change is complete (the signal can arrive before FreeCAD has finished switching), the tab of the active workbench is shown, or an automatic tab is built from its toolbars. Events during background loading and notifications without an actual change are ignored.
3. **Edit mode** (document observer `slotInEdit`/`slotResetEdit`) → shows the matching context tab by `edit_types` and locks the other tabs; on leaving, the tab of the active workbench is shown again.
4. **Width** → `RibbonPage.refit()` measures every group at every reduction level (cached) and chooses the levels with `fit.fit_levels()`. Groups show their pinned items; the others are in the menu behind the group title. Only with the setting *show unpinned* does `fit.fit_extras()` add them where there is room. A group without pinned items always stays at the most reduced level (one button with a menu). The group with the lowest `priority` (layout field, default 0) shrinks first; on a tie the widest, rightmost group.
5. **Tab row** → `RibbonBar._fit_tabs()` shows as many tabs as fit (the rest goes into the » menu). Spare room lets the tools at the top right show their text (workbench); tabs take precedence.
6. **Context menu** → groups report right clicks on buttons, on group menu entries (an event filter, because QMenu would otherwise run the command on a right click) and on empty space as `context_requested`; page and bar add group and tab. A right click in a group menu keeps that menu open with the entry highlighted, so the context menu shows next to what was clicked; the menus close only once an entry is chosen. The component builds the menu: *Edit group…* (`group_edit.py`), *Customize ribbon…* (command `NyroUI_CustomizeRibbon`) and *Ribbon settings…* (opens the Ribbon preferences page). Automatic tabs are not stored in the layout and offer no *Edit group…*. Disabled buttons get no context menu events, so the group looks up the button under the mouse.
7. **Command search** → on first focus all workbenches of the layout are loaded. Entries come from the layout (with the location "Tab › Group") and from `Gui.listCommands()`. The search deliberately uses no fallback actions: `Gui.isCommandActive` crashes for some commands without a matching document. Texts come from the QActions because `getInfo()` is not translated.

Buttons use the original QActions of the commands, so enabled and checked states are correct without polling. Commands without a QAction of their own get a fallback action whose enabled state is updated on selection and edit-mode changes.

## Ring menu flow

1. Trigger: command `NyroUI_RingMenu` (shortcut managed by FreeCAD; only enabled while Nyro UI is active) or the chosen mouse side button. Opens only while a 3D view is the active tab (`mainwindow.is_3d_view_active()`), not on the start page or other views.
2. `core/context.py` takes one snapshot (`situation()`): edit type, kind and number of selected elements, the selected objects (resolved to the owner of a picked element, e.g. the Pad of a face) and whether a body is active. Contexts are tried in three tiers: edit-mode contexts (`edit_types`), then those of the active workbench (`workbenches`), then global ones; within a tier the first context in file order whose conditions all hold is used (`selection`, `object_types` via `isDerivedFrom`, `min_count`/`max_count`, `active_body`). Contexts without `edit_types` apply only outside edit mode. The tiers keep workbench rings from competing with global ones, so only the order inside a tier matters (specific before general). A workbench's general ring has `selection: none`, otherwise it would also take selections that only a global context covers. A workbench that no context names gets automatic contexts for `none` and `object` from its toolbars, ranked after the stored contexts of its tier; they are never stored. The ring editor turns them into stored contexts when such a workbench gets its first own ring, so adding one ring does not silently change the others.
3. Required workbenches are loaded on demand as in the ribbon; entries use the original QActions. Group commands (several variants) become a submenu automatically.
4. A chosen command runs only after the menu has closed, so dialogs of the command get the focus.

## Theme details

- Component order: chrome → theme → overlay → tree style → navigation cube → ribbon → ring menu → face edit → selection info → error hints. On deactivation the panels leave the overlay first, then FreeCAD reloads the original theme.
- FreeCAD loads themes with a delay. Ribbon and tree style rebuild through `PaletteWatcher` once the colors of the main window have changed.
- *Automatic* reads the brightness from the parameter file of the theme selected in FreeCAD, not from the running palette (which can still show the Nyro UI theme while switching).
- FreeCAD quirks worked around:
  - `View/BackgroundColor` has different defaults in the 3D view and in the stylesheet (stylesheet: black). If the parameter was not set before, it is set to the 3D view default on restore instead of being removed.
  - Accent color parameters (`Themes/ThemeAccentColor*`) of the preference pack are not applied (same problem); Nyro UI sets the accent color through its tokens.
  - The overlay stylesheet sets Qt properties (for example the row background of the property editor) that Qt keeps after leaving the overlay. The overlay component records them before and restores them afterwards.
  - FreeCAD shows an overlay's title bar and makes the panel opaque whenever the mouse is over it. The left overlay uses FreeCAD's transparent mode, which keeps it see-through; the title bars are hidden again each time FreeCAD shows them.
  - FreeCAD rebuilds the panels a moment after the tree mode parameters change. Overlay, card and tree style therefore act on `PanelWatcher` callbacks, not only on activation.
  - A tree FreeCAD builds anew does not add documents that are already open (its constructor only listens for new documents). The overlay therefore never changes the tree mode parameters (`Preferences/DockWindows/ComboView|TreeView|PropertyView/Enabled`). That also covers FreeCAD's *General* preferences page: it reads these parameters when the dialog opens and writes its tree mode back on OK, so a mode changed by Nyro UI would be stored as FreeCAD's own and the panels rebuilt (empty tree).
  - When its last panel leaves, FreeCAD slides an overlay area out (Qt property `animation` = 1) and does not slide it back in when panels return; the overlay resets the property, or the tree would stay outside the window after switching on again.
  - FreeCAD lays out an overlay's splitter right below its title bar and restores its own splitter sizes on some changes; the card moves the splitter below its button row and applies its sizes again after each layout.

## Other FreeCAD quirks worked around

- `workbenchActivated` can arrive before FreeCAD has finished switching; Nyro UI evaluates the change afterwards.
- `GetContents()` of a parameter group reports the type "Unsigned Long", while the setters are called "Unsigned".
- `Gui.isCommandActive` can crash (segmentation fault) for some commands; the command search does not call it.

## Decisions

- **No polling:** everything is driven by signals and observers.
- **No third-party libraries:** only Qt through FreeCAD's PySide wrapper.
- **No backward compatibility during development:** formats and parameters may change; there are no migrations.
- **Shortcuts** (toggle `Ctrl+Shift+U`, ring menu `Shift+Space`, search `Ctrl+F`) are stored by FreeCAD like any command shortcut; all three are edited together on the *General* preferences page, which writes them there and checks for conflicts.
- **Overlay:** the tree floats alone on the left with the full height; properties and tasks share one card on the right, switched by *Data \| View \| Tasks*, with a solid background so fields stay readable over the model. Surfaces over the 3D view (card, tree pills) use `palette.elevated()`: lighter than what is below them, as raised surfaces are in both themes. When a task opens, the card shows it and returns afterwards. Other visible docked panels go into the overlay of their dock area. Nyro UI arranges the panels itself, so FreeCAD's overlay title bars (with their buttons for transparency, auto-hide and docking) stay hidden.
- **Loading workbenches:** FreeCAD cannot load a workbench without activating it. Nyro UI activates required workbenches briefly on first use and switches back, like FreeCAD's own background loading (about 0.2–0.9 s per workbench the first time).
- **Ring menu mouse button:** only the side buttons (back/forward) can be chosen, off by default. Right and middle buttons are used by the navigation styles.
- **German terms** of Nyro UI's own texts follow FreeCAD's translations (for example "Festkörper", "Oberfläche", "Zeichnungsblatt"). Command names come directly from FreeCAD.
- **Selection filter** at the top right shows no text: FreeCAD shows the last chosen filter there even when no filter is active, which would be misleading as a label.
- **No context toolbar on selection:** FreeCAD 26.3 shows its own *Face Tools* panel when a face is selected.
- **Preferences split by subject:** one page per part of the interface (General, Ribbon, Ring menu) instead of one long page, so everything about one part is in one place and each page fits without scrolling. The shortcuts stay together on *General*.
- **Focused ribbon:** the default layout pins one or two commands per group (three for the Part booleans), shown as large buttons with labels; everything else is in the menu behind the group title, as in Fusion. Showing unpinned commands whenever there is room is opt-in, because it brings back the density of the classic toolbars. Exception: the *Edit Sketch* context tab keeps the drawing, constraint and modify tools visible as icon grids without labels, because they are used constantly while sketching.
- **Rollback in the model tree, no timeline bar:** in FreeCAD the body in the tree already is the history, so a separate strip below the 3D view repeated it and took height from the model. The tip is marked in the tree, as SolidWorks, Onshape and Inventor do; it works for every body, not only the active one.
- **Errors as cause and follow-ups:** FreeCAD's recompute stops at the first failure; everything after it keeps its old result without a mark. Showing every failed or stale object would bury the one that matters, so only causes are listed and the rest is counted. The explanations are a short, conservative list of message patterns (FreeCAD's messages are English only and not stable across versions): wrong advice would be worse than FreeCAD's own text, which is always kept in the tooltip.
- **Pills over the 3D view instead of panels:** measures and problems are short and belong to what is on screen, so they float over the model (bottom: measures, top: problems) and disappear by themselves; nothing is added to the card or the status bar.
- **Parameters in the card:** a page of Nyro UI's own next to FreeCAD's panels; the splitter gets no height while it is shown, as in the compact card. Only in the overlay, since the card exists only there.
- **Clean room:** no code taken from other ribbon or pie menu addons.
