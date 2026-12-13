# SPDX-License-Identifier: MIT
"""Send to slicer, without widgets: finding slicers, exporting, launching.

A slicer is stored as a name and a command line prefix; the exported file is
appended as the last argument. Slicers accept models only as files given on
the command line (their URL schemes take download links, not local files).
"""

import glob
import json
import os
import re
import shutil
import sys

import FreeCAD as App
from PySide import QtCore

from .core import paths, settings

# Format id -> (label, file extension). 3MF first: the default.
FORMATS = {
    "3mf": ("3MF", "3mf"),
    "stl": ("STL", "stl"),
    "step": ("STEP", "step"),
    "obj": ("OBJ", "obj"),
    "amf": ("AMF", "amf"),
}
DEFAULT_FORMAT = "3mf"

# Fine enough for printing: 0.01 mm chord deviation, 0.1 rad (~6°) between facets.
LINEAR_DEFLECTION = 0.01
ANGULAR_DEFLECTION = 0.1

# Containers whose shape is the compound of their children: the children are sent instead.
_CONTAINER_TYPES = ("App::Part", "App::DocumentObjectGroup")


class Slicer:
    def __init__(self, name: str, command: list):
        self.name = name
        self.command = list(command)

    def to_dict(self) -> dict:
        return {"name": self.name, "command": self.command}

    def __eq__(self, other) -> bool:
        return isinstance(other, Slicer) and self.command == other.command


# Known slicers: name, Linux executables, flatpak ids, AppImage file prefixes,
# macOS app bundles, Windows executables relative to the program folders.
_KNOWN = (
    ("PrusaSlicer", ("prusa-slicer", "PrusaSlicer"), ("com.prusa3d.PrusaSlicer",), ("PrusaSlicer",),
     ("PrusaSlicer.app", "Original Prusa Drivers/PrusaSlicer.app"), ("Prusa3D/PrusaSlicer/prusa-slicer.exe",)),
    ("OrcaSlicer", ("orca-slicer", "OrcaSlicer"), ("io.github.softfever.OrcaSlicer", "com.orcaslicer.OrcaSlicer"),
     ("OrcaSlicer",), ("OrcaSlicer.app",), ("OrcaSlicer/orca-slicer.exe",)),
    ("Bambu Studio", ("bambu-studio", "BambuStudio"), ("com.bambulab.BambuStudio",), ("BambuStudio", "Bambu_Studio"),
     ("BambuStudio.app",), ("Bambu Studio/bambu-studio.exe",)),
    ("UltiMaker Cura", ("cura", "UltiMaker-Cura"), ("com.ultimaker.cura",), ("UltiMaker-Cura", "Ultimaker-Cura"),
     ("UltiMaker Cura.app", "Ultimaker Cura.app"), ("UltiMaker Cura */UltiMaker-Cura.exe",)),
    ("SuperSlicer", ("superslicer", "SuperSlicer"), ("com.superslicer.SuperSlicer",), ("SuperSlicer",),
     ("SuperSlicer.app",), ("SuperSlicer/superslicer.exe",)),
    ("ElegooSlicer", ("elegoo-slicer", "ElegooSlicer"), (), ("ElegooSlicer",),
     ("ElegooSlicer.app",), ("ElegooSlicer/elegoo-slicer.exe",)),
)

_APPIMAGE_DIRS = ("~/Applications", "~/applications", "~/AppImages", "~/appImages", "~/appimages",
                  "~/.local/bin", "~/bin", "~/Downloads", "~/Desktop")
_FLATPAK_DIRS = ("/var/lib/flatpak/app", "~/.local/share/flatpak/app")


def _host_prefix() -> list:
    """Inside a flatpak FreeCAD, slicers on the host are started through flatpak-spawn."""
    return ["flatpak-spawn", "--host"] if os.path.exists("/.flatpak-info") else []


def _newest(files: list) -> str:
    return max(files, key=os.path.getmtime) if files else ""


def _find_linux(exes, flatpaks, appimages) -> list:
    for exe in exes:
        path = shutil.which(exe)
        if path:
            return [path]
    for flatpak in flatpaks:
        if any(os.path.isdir(os.path.join(os.path.expanduser(d), flatpak)) for d in _FLATPAK_DIRS):
            return ["flatpak", "run", flatpak]
    found = []
    for folder in _APPIMAGE_DIRS:
        folder = os.path.expanduser(folder)
        for prefix in appimages:
            for path in glob.glob(os.path.join(folder, "*.AppImage")) + glob.glob(os.path.join(folder, "*.appimage")):
                if os.path.basename(path).lower().startswith(prefix.lower()) and os.access(path, os.X_OK):
                    found.append(path)
    newest = _newest(found)
    return [newest] if newest else []


def _find_macos(bundles) -> list:
    for folder in ("/Applications", os.path.expanduser("~/Applications")):
        for bundle in bundles:
            path = os.path.join(folder, bundle)
            if os.path.isdir(path):
                return ["open", "-a", path]
    return []


def _find_windows(relative_paths) -> list:
    bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        bases.append(os.path.join(local, "Programs"))
    for base in filter(None, bases):
        for relative in relative_paths:
            newest = _newest(glob.glob(os.path.join(base, relative)))
            if newest:
                return [newest]
    return []


def detect() -> list:
    """Slicers installed in their usual places, one entry per known slicer."""
    result = []
    for name, exes, flatpaks, appimages, bundles, windows in _KNOWN:
        if sys.platform == "darwin":
            command = _find_macos(bundles)
        elif sys.platform == "win32":
            command = _find_windows(windows)
        else:
            command = _find_linux(exes, flatpaks, appimages)
            if command:
                command = _host_prefix() + command
        if command:
            result.append(Slicer(name, command))
    return result


def slicer_for_program(path: str) -> Slicer:
    """A slicer entry for a program the user picked (an executable, AppImage or .app)."""
    path = os.path.normpath(path)
    if sys.platform == "darwin" and path.endswith(".app"):
        command = ["open", "-a", path]
    else:
        command = _host_prefix() + [path]
    stem = os.path.basename(path)
    lowered = stem.lower()
    for name, exes, _flatpaks, appimages, _bundles, _windows in _KNOWN:
        if any(lowered.startswith(p.lower()) for p in exes + appimages + (name,)):
            return Slicer(name, command)
    stem = re.split(r"[._-](?=v?\d)|\.(?:exe|app|appimage)$", stem, flags=re.IGNORECASE)[0]
    return Slicer(stem or path, command)


def parse_slicers(text: str) -> list:
    try:
        data = json.loads(text) if text else []
    except ValueError:
        return []
    slicers = []
    for entry in data if isinstance(data, list) else []:
        if not isinstance(entry, dict):
            continue
        name, command = entry.get("name"), entry.get("command")
        if isinstance(name, str) and isinstance(command, list) and command \
                and all(isinstance(part, str) and part for part in command):
            slicers.append(Slicer(name, command))
    return slicers


def dump_slicers(slicers: list) -> str:
    return json.dumps([s.to_dict() for s in slicers])


def configured() -> list:
    """The stored slicers; detected once, the first time they are needed."""
    text = settings.slicers_json()
    if text:
        return parse_slicers(text)
    found = detect()
    store(found)
    return found


def store(slicers: list) -> None:
    settings.set_slicers_json(dump_slicers(slicers))


def program_path(entry: Slicer) -> str:
    """The program file of an entry (the .app, the executable), "" for a flatpak."""
    command = entry.command[2:] if entry.command[:2] == ["flatpak-spawn", "--host"] else entry.command
    if command[:2] == ["open", "-a"] and len(command) > 2:
        return command[2]
    if command[:2] == ["flatpak", "run"]:
        return ""
    return command[0]


def flatpak_icon(entry: Slicer) -> str:
    """The icon file a flatpak exports for its app, "" if there is none."""
    command = entry.command[2:] if entry.command[:2] == ["flatpak-spawn", "--host"] else entry.command
    if command[:2] != ["flatpak", "run"] or len(command) < 3:
        return ""
    app = command[2]
    for base in ("/var/lib/flatpak/exports/share/icons/hicolor", "~/.local/share/flatpak/exports/share/icons/hicolor"):
        base = os.path.expanduser(base)
        for size in ("scalable", "256x256", "128x128", "64x64", "48x48"):
            for ext in ("svg", "png"):
                path = os.path.join(base, size, "apps", "%s.%s" % (app, ext))
                if os.path.isfile(path):
                    return path
    return ""


def default_folder() -> str:
    """In the home folder, so slicers in a flatpak or snap sandbox can read the file."""
    return paths.user_dir("slicer")


# Objects -----------------------------------------------------------------------------

def _solid_shape(obj):
    try:
        import Part

        shape = Part.getShape(obj)
    except Exception:
        return None
    return shape if not shape.isNull() and shape.Solids else None


def _owner(obj):
    """A Part Design feature is sent as its body."""
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    if parent is not None and parent.isDerivedFrom("PartDesign::Body"):
        return parent
    return obj


def _is_container(obj) -> bool:
    return any(obj.isDerivedFrom(t) for t in _CONTAINER_TYPES)


def _shown(obj) -> bool:
    """Visible, and so are all the containers it is in."""
    while obj is not None:
        if not getattr(obj, "Visibility", True):
            return False
        obj = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    return True


def objects_to_send(doc, selection: list) -> list:
    """The selected solids (a feature counts as its body), else every visible solid."""
    if selection:
        candidates = []
        for obj in selection:
            # A selected container stands for the visible objects in it.
            if _is_container(obj):
                candidates += [o for o in obj.OutListRecursive if _owner(o) is o and _shown(o)]
            else:
                candidates.append(_owner(obj))
    else:
        candidates = [obj for obj in doc.Objects if _owner(obj) is obj and _shown(obj)]
    result = []
    for obj in candidates:
        if obj not in result and not _is_container(obj) and _solid_shape(obj) is not None:
            result.append(obj)
    return result


def failed_objects(objects: list) -> list:
    """Objects to send whose result is stale: they, or what they are built from,
    have a recompute error. For a body only the features up to its tip count."""
    failed = []
    for obj in objects:
        base = obj.Tip if obj.isDerivedFrom("PartDesign::Body") and obj.Tip is not None else obj
        if any("Invalid" in o.State for o in [obj, base] + base.OutListRecursive):
            failed.append(obj)
    return failed


# Export and launch ------------------------------------------------------------------

def _file_name(doc, objects: list, fmt: str) -> str:
    base = doc.Label if len(objects) != 1 else "%s_%s" % (doc.Label, objects[0].Label)
    base = re.sub(r"[^\w.-]+", "_", base).strip("._") or "model"
    return "%s.%s" % (base, FORMATS[fmt][1])


def export(doc, objects: list, fmt: str, folder: str) -> str:
    """Writes the objects into one file in the folder; returns its path. Raises on failure."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, _file_name(doc, objects, fmt))
    if fmt == "step":
        import Import

        Import.export(objects, path)
        return path
    import Mesh
    import MeshPart

    # Meshes go into a hidden temporary document, so the user's document and its undo stay untouched.
    active = App.ActiveDocument
    temp = App.newDocument("NyroUISlicer", hidden=True, temp=True)
    try:
        meshes = []
        for obj in objects:
            mesh = temp.addObject("Mesh::Feature", "Mesh")
            mesh.Label = obj.Label
            mesh.Mesh = MeshPart.meshFromShape(Shape=_solid_shape(obj), LinearDeflection=LINEAR_DEFLECTION,
                                               AngularDeflection=ANGULAR_DEFLECTION, Relative=False)
            meshes.append(mesh)
        Mesh.export(meshes, path)
    finally:
        App.closeDocument(temp.Name)
        if active is not None and App.ActiveDocument is not active:
            App.setActiveDocument(active.Name)
    return path


def _clean_environment() -> QtCore.QProcessEnvironment:
    """The environment without what FreeCAD's AppImage set up for itself (its
    libraries, Python and Qt plugins), which would break another AppImage."""
    env = QtCore.QProcessEnvironment.systemEnvironment()
    appdir = os.environ.get("APPDIR")
    if not appdir:
        return env
    for key in env.keys():
        if key in ("APPDIR", "APPIMAGE", "ARGV0", "OWD"):
            env.remove(key)
            continue
        value = env.value(key)
        if appdir not in value:
            continue
        kept = [p for p in value.split(os.pathsep) if p and not p.startswith(appdir)]
        if kept:
            env.insert(key, os.pathsep.join(kept))
        else:
            env.remove(key)
    return env


def launch(slicer: Slicer, path: str) -> bool:
    """Starts the slicer with the file, independent of FreeCAD."""
    process = QtCore.QProcess()
    process.setProgram(slicer.command[0])
    process.setArguments(slicer.command[1:] + [path])
    process.setProcessEnvironment(_clean_environment())
    result = process.startDetached()
    return bool(result[0] if isinstance(result, tuple) else result)
