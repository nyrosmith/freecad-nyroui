# SPDX-License-Identifier: MIT
"""Images that follow a sketch (core/image_pin.py).

*Pin image* (`NyroUI_PinImage`) pins the geometry of the sketch in edit (or
the selected sketch) to an image plane parallel to it. From then on every
change of the sketch's geometry fits the image under it again. The fit runs
synchronously in the document observer, so it lands in the same undo step as
the constraint or drag that caused it; a deferred change would not be undone
with it.

While a pinned sketch is in edit a pill at the bottom of the 3D view says how
well the image fits (largest deviation of a pinned point) and offers *Unpin*.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..command_ids import PIN_IMAGE
from ..core import context, image_pin, mainwindow, measure, settings
from ..core.i18n import translate
from .hud import BOTTOM, Hud, alive

WARNING = "⚠"
POOR_FIT = 0.02  # largest deviation above this share of the image size: warn


class _DocumentObserver:
    def __init__(self, on_sketch_changed):
        self._on_sketch_changed = on_sketch_changed

    def slotChangedObject(self, obj, prop):  # noqa: N802 - FreeCAD API
        if prop in ("Geometry", "Placement") and image_pin.is_sketch(obj):
            self._on_sketch_changed(obj)


class _EditObserver:
    def __init__(self, on_change):
        self._on_change = on_change

    def slotInEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._on_change()

    def slotResetEdit(self, _vp):  # noqa: N802 - FreeCAD API
        self._on_change()


class ImagePin:
    name = "image_pin"

    def __init__(self):
        self._hud = None
        self._observer = None
        self._edit_observer = None
        self._view_connection = None
        self._timer = None
        self._fitting = False
        self._fits = {}  # image name -> last Fit, for the pill
        self._message = ""  # a hint shown instead of the fit, until the edit ends

    def activate(self) -> None:
        if not settings.command_enabled(PIN_IMAGE):
            return
        self._hud = Hud(BOTTOM)
        self._timer = QtCore.QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._update)
        self._observer = _DocumentObserver(self._on_sketch_changed)
        App.addDocumentObserver(self._observer)
        self._edit_observer = _EditObserver(self._on_edit_changed)
        Gui.addDocumentObserver(self._edit_observer)
        self._view_connection = mainwindow.connect_view_activated(lambda *_a: self._timer.start())
        self._update()

    def deactivate(self) -> None:
        if self._observer is not None:
            App.removeDocumentObserver(self._observer)
            self._observer = None
        if self._edit_observer is not None:
            Gui.removeDocumentObserver(self._edit_observer)
            self._edit_observer = None
        mainwindow.disconnect(self._view_connection)
        self._view_connection = None
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._hud is not None:
            if alive(self._hud):
                self._hud.stop()
            self._hud = None
        self._fits = {}

    # Command -------------------------------------------------------------------------

    def can_pin(self) -> bool:
        return self._hud is not None and _target_sketch() is not None

    def pin(self) -> None:
        """Pins the sketch in edit (or the selected one) to an image parallel to it."""
        sketch = _target_sketch()
        if sketch is None or self._hud is None:
            return
        image = self._choose_image(sketch)
        if image is None:
            return
        doc = sketch.Document
        doc.openTransaction(translate("Pin image"))
        try:
            image_pin.pin(sketch, image)
            self._fit(sketch, image)
        finally:
            doc.commitTransaction()
        _prepare_view(image)
        self._message = ""
        self._timer.start()

    def _choose_image(self, sketch):
        selected = [obj for obj in Gui.Selection.getSelection() if image_pin.is_image(obj)]
        images = image_pin.parallel_images(sketch)
        candidates = [obj for obj in selected if obj in images] or images
        if not candidates:
            self._message = translate("No image parallel to the sketch: import one on the sketch plane first")
            self._timer.start()
            return None
        if len(candidates) == 1:
            return candidates[0]
        labels = [obj.Label for obj in candidates]
        label, ok = QtWidgets.QInputDialog.getItem(
            Gui.getMainWindow(), translate("Pin image"), translate("Image to pin to the sketch:"),
            labels, 0, False)
        return candidates[labels.index(label)] if ok else None

    def unpin(self, image) -> None:
        doc = image.Document
        doc.openTransaction(translate("Unpin image"))
        try:
            image_pin.unpin(image)
        finally:
            doc.commitTransaction()
        self._fits.pop(image.Name, None)
        self._timer.start()

    # Following -----------------------------------------------------------------------

    def _on_sketch_changed(self, sketch) -> None:
        # Undo, redo and opening a file restore the image themselves.
        doc = sketch.Document
        if self._fitting or doc.Transacting or doc.Restoring:
            return
        images = image_pin.pinned_images(sketch)
        for image in images:
            self._fit(sketch, image)
        if images:
            self._timer.start()

    def _fit(self, sketch, image) -> None:
        self._fitting = True
        try:
            result = image_pin.fit(sketch, image)
        except Exception as exc:  # never break the sketcher's own change
            App.Console.PrintWarning("Nyro UI: fitting %s failed: %s\n" % (image.Label, exc))
            result = None
        finally:
            self._fitting = False
        self._fits[image.Name] = result

    def _on_edit_changed(self) -> None:
        self._message = ""
        self._timer.start()

    # Pill ----------------------------------------------------------------------------

    def _update(self) -> None:
        if self._hud is None:
            return
        if not alive(self._hud):
            self._hud = Hud(BOTTOM)
        view = mainwindow.active_3d_view()
        sketch = context.edit_object()
        if view is None or not image_pin.is_sketch(sketch):
            self._hud.hide()
            return
        self._hud.clear()
        if self._message:
            self._hud.add_text(self._message)
            self._hud.add_close(self._clear_message)
            self._hud.show_over(view)
            return
        images = image_pin.pinned_images(sketch)
        if not images:
            self._hud.hide()
            return
        image = images[0]
        result = self._fits.get(image.Name)
        if result is None:
            self._fit(sketch, image)
            result = self._fits.get(image.Name)
        self._describe(image, result)
        self._hud.add_button(translate("Unpin"), lambda: self.unpin(image),
                             translate("The image stops following the sketch and stays where it is"))
        self._hud.show_over(view)

    def _describe(self, image, result) -> None:
        hud = self._hud
        if result is None:
            hud.add_icon(WARNING)
            hud.add_text(translate("Image pinned, but its geometry is gone"),
                         translate("Pin the image again to the geometry you see now"))
            hud.add_separator()
            return
        size = max(float(image.XSize), float(image.YSize))
        poor = size > 0 and result.max_deviation > POOR_FIT * size
        if poor:
            hud.add_icon(WARNING)
        hud.add_text(translate("Image follows the sketch"))
        hud.add_separator()
        if not result.rotates:
            hud.add_text(translate("only its position: pin at least two points"))
        else:
            hud.add_label(translate("max. deviation"))
            hud.add_value(measure.length(result.max_deviation))
            if poor:
                hud.add_text(translate("a point or a dimension does not match the image"))
        hud.add_separator()

    def _clear_message(self) -> None:
        self._message = ""
        self._timer.start()


def _target_sketch():
    edited = context.edit_object()
    if image_pin.is_sketch(edited):
        return edited
    if edited is not None:
        return None
    return next((obj for obj in Gui.Selection.getSelection() if image_pin.is_sketch(obj)), None)


def _prepare_view(image) -> None:
    """Clicks go through the image to the sketch; an opaque image gets the last
    used transparency, a transparent one sets it."""
    view = image.ViewObject
    if view is None:
        return
    view.Selectable = False
    if view.Transparency == 0:
        view.Transparency = settings.image_transparency()
    else:
        settings.set_image_transparency(view.Transparency)
