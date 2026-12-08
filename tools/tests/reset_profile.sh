#!/bin/bash
# SPDX-License-Identifier: MIT
# Deletes the configuration of the test profile (FREECAD_USER_HOME), keeping Mod/.
: "${FREECAD_USER_HOME:?set FREECAD_USER_HOME}"
find "$FREECAD_USER_HOME" -maxdepth 1 -name "*.cfg" -delete
