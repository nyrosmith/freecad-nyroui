# SPDX-License-Identifier: MIT
"""Updates resources/translations/NyroUI_<lang>.ts from the source code.

Collects all strings passed to translate("...") and QT_TRANSLATE_NOOP(..., "...")
plus the titles of the bundled layout files (ribbon tabs/groups, ring menus). Existing
translations in the .ts files are kept; new strings are added as unfinished.

Usage:  python3 tools/update_translations.py de
Then compile with Qt's lrelease, e.g.:
        pyside6-lrelease freecad/NyroUI/resources/translations/NyroUI_de.ts
"""

import ast
import json
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "freecad", "NyroUI")
CONTEXT = "NyroUI"


def source_strings() -> list:
    found = []
    for folder, _dirs, files in os.walk(ROOT):
        for name in files:
            if not name.endswith(".py"):
                continue
            tree = ast.parse(open(os.path.join(folder, name), encoding="utf-8").read())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
                args = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                if func == "translate" and args:
                    found.append(args[-1])
                elif func == "QT_TRANSLATE_NOOP" and len(args) == 2:
                    found.append(args[1])
                elif func in ("_button", "_tool_button") and args:
                    found.append(args[0])
    for name in os.listdir(os.path.join(ROOT, "resources", "layout")):
        data = json.load(open(os.path.join(ROOT, "resources", "layout", name), encoding="utf-8"))
        for tab in data.get("tabs", []) + data.get("context_tabs", []):
            found.append(tab["title"])
            if tab.get("description"):
                found.append(tab["description"])
            found.extend(group["title"] for group in tab["groups"])
        for ring in data.get("contexts", []):
            found.append(ring["title"])
            found.extend(item["title"] for item in ring["items"] if "title" in item)
    unique = []
    for text in found:
        if text not in unique:
            unique.append(text)
    return unique


def update(lang: str) -> str:
    path = os.path.join(ROOT, "resources", "translations", "NyroUI_%s.ts" % lang)
    existing = {}
    if os.path.exists(path):
        for message in ET.parse(path).getroot().iter("message"):
            existing[message.findtext("source")] = message.find("translation")
    root = ET.Element("TS", version="2.1", language=lang)
    context = ET.SubElement(root, "context")
    ET.SubElement(context, "name").text = CONTEXT
    for text in source_strings():
        message = ET.SubElement(context, "message")
        ET.SubElement(message, "source").text = text
        old = existing.get(text)
        translation = ET.SubElement(message, "translation")
        if old is not None and old.text:
            translation.text = old.text
            if old.get("type"):
                translation.set("type", old.get("type"))
        else:
            translation.set("type", "unfinished")
    ET.indent(root)
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n')
        f.write(ET.tostring(root, encoding="unicode"))
        f.write("\n")
    return path


if __name__ == "__main__":
    print(update(sys.argv[1] if len(sys.argv) > 1 else "de"))
