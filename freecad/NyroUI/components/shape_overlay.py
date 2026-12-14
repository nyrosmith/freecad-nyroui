# SPDX-License-Identifier: MIT
"""Shapes drawn over the model in a 3D view, x-ray style.

Two passes: where the shape is in front of the model it is drawn clearly
(shaded fill, solid outline); where the model hides it, it still shows
faintly (flat fill, dashed outline), so a pocket inside a part reads as
"inside". The model around it (ghosts) turns see-through meanwhile, so a
feature buried in the part is readable. Everything fades in and out.
Nothing in the document changes: nodes are added to the scene graph (and a
material override to the ghosts' view nodes) and removed again.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from ..core import palette

FADE_IN_MS = 120
FADE_OUT_MS = 80
FRAME_MS = 16
VISIBLE_FILL = 0.55  # opacity of the fill in front of the model
HIDDEN_FILL = 0.22  # opacity of the fill behind or inside it
VISIBLE_LINE = 0.95
HIDDEN_LINE = 0.6
GHOST = 0.7  # transparency of the model around the preview
LINE_WIDTH = 2.0
HIDDEN_LINE_WIDTH = 1.0
MAX_HIDDEN_EDGES = 24  # more hidden edges (curved slivers, patterns) are clutter: fill only
DASH = 0xF0F0


def add_color() -> QtGui.QColor:
    return QtGui.QColor("#2fbf71")


def remove_color() -> QtGui.QColor:
    return QtGui.QColor("#e5484d")


def geometry_color() -> QtGui.QColor:
    return palette.strong_accent(palette.current())


def _edge_color(color: QtGui.QColor) -> QtGui.QColor:
    return color.lighter(125) if palette.current().is_dark else color.darker(135)


def _rgb(color: QtGui.QColor):
    return color.redF(), color.greenF(), color.blueF()


class ShapeOverlay:
    """Shows one set of shapes at a time; show() replaces what is shown."""

    def __init__(self):
        self._graph = None
        self._root = None
        self._materials = []  # (SoMaterial, full opacity)
        self._ghosts = []  # (view root node, override material)
        self._opacity = 0.0
        self._target = 0.0
        self._start = 0.0
        self._duration = 0
        self._clock = QtCore.QElapsedTimer()
        self._timer = QtCore.QTimer()
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._animate)
        self.key = None  # what is shown, for the caller

    def show(self, document, items: list, key=None, fade: bool = True, ghosts=()) -> None:
        """items: (shape in global coordinates, QColor). In the active view of
        document. ghosts: view objects made see-through while it shows."""
        self._remove()
        self.key = key
        if not items:
            return
        try:
            from pivy import coin

            graph = Gui.getDocument(document.Name).ActiveView.getSceneGraph()
        except Exception:
            return  # no 3D view (start page, drawing)
        root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        pick.setOverride(True)
        root.addChild(pick)
        front = coin.SoSeparator()
        behind = coin.SoAnnotation()  # no depth test: the parts the model hides
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        behind.addChild(light)
        offset = coin.SoPolygonOffset()  # in front of model faces it lies on
        offset.factor = -2.0  # curved faces shared with the model need more than the minimum
        offset.units = -8.0
        front.addChild(offset)
        for shape, color in items:
            mesh = _mesh(shape, coin)
            lines = _lines(shape, coin)
            front.addChild(self._part(coin, mesh, lines, color, VISIBLE_FILL, VISIBLE_LINE, LINE_WIDTH, 0, True))
            hidden_lines = lines if mesh is None or len(shape.Edges) <= MAX_HIDDEN_EDGES else None
            behind.addChild(self._part(coin, mesh, hidden_lines, color, HIDDEN_FILL, HIDDEN_LINE, HIDDEN_LINE_WIDTH,
                                       DASH, False))
        root.addChild(front)
        root.addChild(behind)
        graph.addChild(root)
        for view_object in ghosts:
            node = getattr(view_object, "RootNode", None)
            if node is None:
                continue
            material = coin.SoMaterial()
            material.setOverride(True)
            node.insertChild(material, 0)
            self._ghosts.append((node, material))
        self._graph, self._root = graph, root
        self._opacity = 0.0 if fade else 1.0
        self._apply()
        self._fade_to(1.0, FADE_IN_MS if fade else 0)

    def hide(self, fade: bool = True) -> None:
        if self._root is None:
            return
        self.key = None
        if fade:
            self._fade_to(0.0, FADE_OUT_MS)
        else:
            self._remove()

    def stop(self) -> None:
        self._timer.stop()
        self._remove()

    # Scene graph ---------------------------------------------------------------------

    def _part(self, coin, mesh, lines, color, fill, line, width, pattern, shaded):
        node = coin.SoSeparator()
        if mesh is not None:
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*_rgb(color))
            if shaded:
                r, g, b = _rgb(color)
                material.emissiveColor.setValue(r * 0.35, g * 0.35, b * 0.35)
                material.specularColor.setValue(0.0, 0.0, 0.0)
            node.addChild(material)
            self._materials.append((material, fill))
            hints = coin.SoShapeHints()
            hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
            hints.creaseAngle = 0.6
            node.addChild(hints)
            node.addChild(mesh)
        if lines is not None:
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*_rgb(_edge_color(color)))
            node.addChild(material)
            self._materials.append((material, line))
            style = coin.SoDrawStyle()
            style.lineWidth = width + (1.5 if mesh is None else 0.0)  # lines alone (a sketch) need more weight
            if pattern:
                style.linePattern = pattern
            node.addChild(style)
            lines_light = coin.SoLightModel()
            lines_light.model = coin.SoLightModel.BASE_COLOR
            node.addChild(lines_light)
            node.addChild(lines)
        return node

    def _remove(self) -> None:
        self._timer.stop()
        if self._root is not None and self._graph is not None:
            try:
                self._graph.removeChild(self._root)
            except Exception as exc:  # the view is gone, and with it the overlay
                App.Console.PrintLog("Nyro UI: overlay not removed: %s\n" % exc)
        for node, material in self._ghosts:
            try:
                index = node.findChild(material)
                if index >= 0:
                    node.removeChild(index)
            except Exception as exc:
                App.Console.PrintLog("Nyro UI: overlay: override not removed: %s\n" % exc)
        self._ghosts = []
        self._graph = self._root = None
        self._materials = []

    # Fading --------------------------------------------------------------------------

    def _fade_to(self, target: float, duration_ms: int) -> None:
        # By elapsed time, not by frames: a slow redraw (large model, software
        # rendering) shortens the animation instead of stretching it.
        self._start, self._target = self._opacity, target
        if duration_ms <= 0:
            self._opacity = target
            self._finish()
            return
        self._duration = duration_ms
        self._clock.start()
        self._timer.start()

    def _animate(self) -> None:
        progress = min(1.0, self._clock.elapsed() / self._duration)
        self._opacity = self._start + (self._target - self._start) * progress
        if progress >= 1.0:
            self._finish()
            return
        self._apply()

    def _finish(self) -> None:
        self._timer.stop()
        if self._opacity <= 0.0:
            self._remove()
        else:
            self._apply()

    def _apply(self) -> None:
        for material, full in self._materials:
            material.transparency.setValue(1.0 - full * self._opacity)
        for _node, material in self._ghosts:
            material.transparency.setValue(GHOST * self._opacity)


def _tolerance(shape) -> float:
    return min(1.0, max(0.005, shape.BoundBox.DiagonalLength * 0.0015))


def _mesh(shape, coin):
    if not shape.Faces:
        return None
    try:
        points, triangles = shape.tessellate(_tolerance(shape))
    except Exception as exc:
        App.Console.PrintLog("Nyro UI: overlay: tessellation failed: %s\n" % exc)
        return None
    if not triangles:
        return None
    node = coin.SoSeparator()
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), [[p.x, p.y, p.z] for p in points])
    node.addChild(coords)
    faces = coin.SoIndexedFaceSet()
    index = []
    for a, b, c in triangles:
        index.extend((a, b, c, -1))
    faces.coordIndex.setValues(0, len(index), index)
    node.addChild(faces)
    return node


def _seams(shape) -> set:
    seams = set()
    for face in shape.Faces:
        for edge in face.Edges:
            try:
                if edge.isSeam(face):
                    seams.add(edge.hashCode())
            except Exception:
                return seams  # isSeam missing: draw every edge
    return seams


def _smooth(shape, edge) -> bool:
    """True for an edge between two faces that meet tangentially (a boolean
    may split one curved surface into many faces: their borders are clutter)."""
    import Part

    try:
        faces = shape.ancestorsOfType(edge, Part.Face)
        if len(faces) != 2:
            return False
        point = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)
        normals = [face.normalAt(*face.Surface.parameter(point)) for face in faces]
    except Exception as exc:  # odd geometry: keep the edge
        App.Console.PrintLog("Nyro UI: overlay: edge kept: %s\n" % exc)
        return False
    return abs(normals[0].dot(normals[1])) > 0.999


def _lines(shape, coin):
    """The shape's edges (sketch lines, outlines of solids) as polylines."""
    polylines = []
    deflection = _tolerance(shape)
    seams = _seams(shape)
    for edge in shape.Edges:
        if edge.hashCode() in seams or _smooth(shape, edge):
            continue  # a seam, or between tangent faces: no visible edge
        try:
            points = edge.discretize(Deflection=deflection)
        except Exception as exc:  # a degenerated edge: leave it out
            App.Console.PrintLog("Nyro UI: overlay: edge skipped: %s\n" % exc)
            points = []
        if len(points) >= 2:
            polylines.append(points)
    if not polylines:
        return None
    node = coin.SoSeparator()
    coords = coin.SoCoordinate3()
    flat = [[p.x, p.y, p.z] for line in polylines for p in line]
    coords.point.setValues(0, len(flat), flat)
    node.addChild(coords)
    line_set = coin.SoLineSet()
    counts = [len(line) for line in polylines]
    line_set.numVertices.setValues(0, len(counts), counts)
    node.addChild(line_set)
    return node
