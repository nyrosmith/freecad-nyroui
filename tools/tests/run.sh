#!/bin/bash
# SPDX-License-Identifier: MIT
# Runs one Nyro UI test script inside FreeCAD under a virtual X server.
#
#   tools/tests/run.sh <script.py> [WIDTHxHEIGHT]
#
# Environment:
#   FREECAD            FreeCAD executable (e.g. extracted AppImage: squashfs-root/AppRun)
#   FREECAD_USER_HOME  separate test profile; must contain Mod/FreeCAD-NyroUI (link to this repo)
#   NYROUI_TEST_OUT    folder for logs and screenshots (default /tmp/nyroui-tests)
#   TAG, VARIANT, ...  options read by individual scripts (see README.md)
set -u
: "${FREECAD:?set FREECAD to the FreeCAD executable}"
: "${FREECAD_USER_HOME:?set FREECAD_USER_HOME to a test profile folder}"
export FREECAD_USER_HOME
export NYROUI_TEST_OUT="${NYROUI_TEST_OUT:-/tmp/nyroui-tests}"
mkdir -p "$NYROUI_TEST_OUT"
timeout 300 xvfb-run -a -s "-screen 0 ${2:-1600x1000}x24" "$FREECAD" "$1" > "$NYROUI_TEST_OUT/last_run.log" 2>&1
status=$?
grep -iE "nyroui|traceback|error" "$NYROUI_TEST_OUT/last_run.log" | grep -viE "d-bus|portal" | head -30
exit $status
