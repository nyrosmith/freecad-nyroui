# SPDX-License-Identifier: MIT
"""Markers drawn over the model in a 3D view (always on top, constant size on
screen), e.g. the open ends of a sketch. Shows one set of points at a time."""

import FreeCAD as App
import FreeCADGui as Gui

RING = ("CIRCLE_LINE", 15)
DOT = ("CIRCLE_FILLED", 7)


class Markers:
    def __init__(self):
        self._root = None
        self._graph = None

    def show(self, document, points: list, color) -> None:
        """points: global FreeCAD vectors; color: QColor. In the active view of document."""
        self.clear()
        if not points:
            return
        try:
            from pivy import coin

            graph = Gui.getDocument(document.Name).ActiveView.getSceneGraph()
        except Exception:
            return  # no 3D view (start page, drawing): nothing to mark
        root = coin.SoAnnotation()  # drawn after the scene, never hidden behind the model
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), [[p.x, p.y, p.z] for p in points])
        root.addChild(coords)
        base = coin.SoBaseColor()
        base.rgb = (color.redF(), color.greenF(), color.blueF())
        root.addChild(base)
        for name, size in (RING, DOT):
            markers = coin.SoMarkerSet()
            markers.markerIndex = Gui.getMarkerIndex(name, size)
            root.addChild(markers)
        graph.addChild(root)
        self._root, self._graph = root, graph

    def clear(self) -> None:
        if self._root is not None:
            try:
                self._graph.removeChild(self._root)
            except Exception as exc:  # the view is gone, and with it the marker
                App.Console.PrintLog("Nyro UI: marker not removed: %s\n" % exc)
        self._root = self._graph = None
