# Integration tests

The tests run in a real FreeCAD (26.3 or newer) under a virtual X server (`xvfb-run`). Each script is passed to FreeCAD on startup, runs its steps with delays, writes a log and screenshots to `NYROUI_TEST_OUT` and quits FreeCAD. The screenshots are meant to be looked at; the logs contain the checked states.

## Setup

```
# extract FreeCAD 26.3 as AppImage
./FreeCAD_26.3-Linux-x86_64.AppImage --appimage-extract
export FREECAD=$PWD/squashfs-root/AppRun

# separate test profile with the addon
export FREECAD_USER_HOME=/tmp/nyroui-profile
mkdir -p $FREECAD_USER_HOME/Mod
ln -s /path/to/FreeCAD-NyroUI $FREECAD_USER_HOME/Mod/FreeCAD-NyroUI

export NYROUI_TEST_OUT=/tmp/nyroui-tests
```

## Running

```
tools/tests/reset_profile.sh                                # empty profile
tools/tests/run.sh tools/tests/setup_enable_nyroui.py       # Nyro UI active on start
tools/tests/run.sh tools/tests/ribbon_tabs_edit.py 1366x768
```

`run.sh` prints Nyro UI messages and Python errors from FreeCAD's output; the full log is in `$NYROUI_TEST_OUT/last_run.log`.

## Scripts

| Script | Checks | Log |
|---|---|---|
| `setup_enable_nyroui.py` | Helper: turns Nyro UI on and hides the start page | – |
| `setup_freecad_dark.py` | Helper: sets FreeCAD's theme to "FreeCAD Dark" | – |
| `setup_language_german.py` | Helper: sets FreeCAD's language to German | – |
| `setup_no_notifications.py` | Helper: turns off FreeCAD's notification area | – |
| `ribbon_tabs_edit.py` | Toggle on and off (toolbars come back), all tabs, workbench per tab, context tab while sketching | `log.txt` |
| `visual_tabs.py` | Screenshots of several tabs and sketch editing; overlay state. `TAG` names the set | `<TAG>_log.txt` |
| `toggle_autohide_prefs.py` | Start in Nyro UI mode, toggle by shortcut, auto-hide, preferences pages, layout editor | `t3_log.txt` |
| `preferences_pages.py` | Preferences dialog: pages General, Ribbon, Ring menu in this order; the gear opens General, the context menu opens Ribbon; OK applies the settings exactly once | `<TAG>_log.txt` |
| `autohide_popup.py` | Popup of the collapsed ribbon | `t4_log.txt` |
| `overlay_panels.py` | Overlay layout: property view moved out of the Model panel into a panel of its own without title bar, tree keeps the open document across every switch, tree overlay at most 300 px, card compact without selection (mouse passes below it), card follows a task dialog, original interface restores FreeCAD's combined Model panel and all parameters, switching back and reload keep the card intact | `<TAG>_log.txt` |
| `overlay_roundtrip.py` | On: Model panel and property view in the overlay; off: FreeCAD's combined Model panel docked again | `t5_log.txt` |
| `restart_part1_quit_active.py`, `restart_part2_check.py` | Quit with Nyro UI active, restart, original state afterwards (run one after the other) | `t6_log.txt` |
| `ring_menu.py` | Ring menu in all contexts, submenu, selection by release, side button, editor | `<TAG>_log.txt` |
| `ring_quick_edit.py` | Right click in the open ring: replace a command (popover), add the same command again on a free place, remove it, remove in an automatic ring (the workbench's automatic rings become own rings); the ring opens again after each change | `<TAG>_log.txt` |
| `ring_editor.py` | Ring editor tree: a row opens its ring, muted rows name and show what opens instead (read-only) and get an own ring, special cases are inserted where they open, duplicates are not created, a shared ring is only taken out of one workbench, a workbench without rings shows its automatic ring and keeps it when it gets its first own ring, OK saves; the ring menu uses automatic rings only for workbenches without rings | `<TAG>_log.txt`, `<TAG>_start.png`, `<TAG>_muted.png`, `<TAG>_automatic.png` |
| `theme_roundtrip.py` | Theme on and off, all parameters unchanged afterwards (`param diff`), property editor without theme leftovers. `VARIANT` = `auto`/`dark`/`light`, `OVERLAY` = `1`/`0` | `<TAG>_log.txt` |
| `tree_rollback.py` | Rollback line below the tip of a body that is not active, dragging it moves the tip, faded features after the tip. `VARIANT` as above | `<TAG>_log.txt`, `<TAG>_before/dragging/after.png` |
| `tree_search.py` | Search field above the model tree: matches highlighted, their collapsed parents expanded and collapsed again, first match scrolled into view, Enter selects it, *No match*, a real mouse click focuses the field, removed on deactivation. Needs `xdotool`. `OVERLAY` = `1`/`0` | `<TAG>_log.txt`, `<TAG>_*.png` |
| `selection_info.py` | Pill at the bottom of the 3D view with the measures of the selection: edge length, circle Ø, face area, distance of two vertices, distance and angle of two faces, size and volume of an object; hidden without selection, for an origin plane and in sketch edit, removed on deactivation | `<TAG>_log.txt`, `<TAG>_<case>.png` |
| `error_hints.py` | Recompute errors: a pocket on an open sketch is named as the cause ("The sketch is not closed", *Edit sketch*), the chamfer after it as a follow-up, also in the model tree; two causes are stepped through, × hides until the problems change, *Edit sketch* opens the sketch (the pocket's problem is not shown while the sketch is edited), a clean recompute removes everything | `<TAG>_log.txt`, `<TAG>_*.png` |
| `error_fixes.py` | A fillet too large: *works up to …* and *Use …* fix it; a pocket on a sketch with a small gap: open ends marked, *Close gap* fixes it, undo brings it back; deleting the cause removes the pill; Part fillet too large; formula typo → *Use Thickness*; pocket into the air → *Reverse direction* |
| `error_more.py` | A fillet broken by a change: *after “Change Radius”* and *Undo*; redundant constraints named and removed; conflicting ones named and selected in the open sketch; lost edge and lost attachment face named, *Choose new reference* opens the feature or the attachment editor | `<TAG>_log.txt`, `<TAG>_*.png` |
| `error_popup.py` | FreeCAD's error popup taken over: a pad of length zero applied in its task dialog shows the pill with plain text (no actions, dialog stays open) and no popup; an unknown error raw in the pill; a known warning in plain words; another warning keeps FreeCAD's popup, an error added to it goes into the pill; switched off, FreeCAD's popup again | `<TAG>_log.txt`, `<TAG>_*.png` |
| `error_workbenches.py` | Runs `tools/error_zoo.py` (error documents for PartDesign, Part, Spreadsheet, Draft, Assembly and links; also for trying by hand) and checks the plain text of every cause; *Allow several solids* fixes a second solid; spreadsheet cells with errors named, *Use width* corrects a misspelt alias in a cell, *Go to …* opens the sheet at the next one; a link into a moved file linked again; a fillet too large through `Parameters.Corner`: *Use …* sets the parameter and keeps the formula | `<TAG>_log.txt`, `<TAG>_Zoo_*.png` |
| `parameter_card.py` | Card page *ƒx* (Parameters): variables of a variable set and aliased spreadsheet cells, users in the tooltip, unused ones dimmed; editing recomputes and is one undo step, `=…` sets an expression, Up steps by one, an invalid value shows a message, an added parameter appears, a task switches to Tasks and back | `<TAG>_log.txt`, `<TAG>_list.png`, `<TAG>_edited.png` |
| `sketch_parameters.py` | Card page *ƒx*: named sketch dimensions listed under the sketch, reference dimensions read only, users in the tooltip; editing changes sketch and pad (one undo step), a bare number keeps the unit, `=…` sets an expression, Up steps by one, a value the sketch rejects shows a message and keeps the old one | `<TAG>_log.txt`, `<TAG>_list.png`, `<TAG>_edited.png` |
| `face_edit.py` | Double-click on a face edits the feature that created it: pad top → Pad, pocket floor → Pocket, fillet face → Fillet | `<TAG>_log.txt`, `<TAG>_<target>.png` |
| `ribbon_context_menu.py` | Right click in the ribbon: *Edit group…* from a button edits that group in place (shade, open menu, tabs locked, unpin saved), from a group menu entry without running it (the group menu stays open behind the context menu, closed after the choice), disabled button, empty area, *Customize ribbon…* starts the edit mode | `<TAG>_log.txt` |
| `doc_state.py` | Undo/Redo tooltips name the step, without FreeCAD's own HTML; Save marks unsaved changes, also after switching documents; *Copy diagnostics* fills the clipboard | `<TAG>_log.txt`, `<TAG>_*.png` |
| `ribbon_whats_this.py` | Every ribbon command button carries What's This and status tip of its command; Shift+F1 and a click on *Pad* opens its help page | `<TAG>_log.txt` |
| `ribbon_edit_mode.py` | Edit mode: move a command and a group by drag, unpin by dragging across the divider, add a command, undo, cancel (nothing saved), done (saved; a layout equal to the default is stored as no change) | `<TAG>_log.txt`, `<TAG>_enter.png`, `<TAG>_edited.png` |
| `auto_tabs.py` | Automatic tabs for workbenches not in the layout (Draft, Mesh) and return | `t11_log.txt` |
| `ux_features.py` | Shortcut overview on first activation, command search (`QUERY`, default "fill"), locked tabs while sketching, Sketch tab, preferences pages | `<TAG>_log.txt` |

Expected results are noted as comments or log lines in each script; deviations appear as `ERR` in the log.

## README screenshots

```
tools/tests/run.sh tools/tests/setup_enable_nyroui.py
tools/tests/run.sh tools/tests/setup_no_notifications.py
NYROUI_SHOT_THEME=dark  tools/tests/run.sh tools/screenshots.py 1600x1000
NYROUI_SHOT_THEME=light tools/tests/run.sh tools/screenshots.py 1600x1000
```

The images are written to `docs/images`.

## README demo

Needs `xdotool` (real mouse buttons) and ImageMagick (`convert`). Records in a fresh profile, so FreeCAD starts with its first start dialog and the classic interface:

```
tools/tests/reset_profile.sh
tools/tests/run.sh tools/tests/setup_no_notifications.py
tools/tests/run.sh tools/demo_gif.py 1280x800
```

The GIF is written to `docs/images/demo.gif`.

## Error GIFs

`fillet_fix.gif` (fillet and chamfer too large, *Use …* in the pill) and `error_fixes.gif` (Close gap, Use Thickness, Reverse direction), with Nyro UI switched on:

```
tools/tests/reset_profile.sh
tools/tests/run.sh tools/tests/setup_no_notifications.py
tools/tests/run.sh tools/tests/setup_enable_nyroui.py
NYROUI_GIF=fillet tools/tests/run.sh tools/error_gif.py 1600x900
NYROUI_GIF=fixes  tools/tests/run.sh tools/error_gif.py 1600x900
```

The GIFs are written to `docs/images`. Recording and input helpers for both scripts: `tools/gif_tools.py`.
