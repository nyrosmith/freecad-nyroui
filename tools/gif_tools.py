# SPDX-License-Identifier: MIT
"""Recording animated GIFs of FreeCAD for the docs: frames with a drawn mouse
pointer, click rings and a caption, joined with ImageMagick (`convert`).

Shared by tools/demo_gif.py and tools/error_gif.py. Load it by path, the
scripts run inside FreeCAD without this folder on sys.path:

    spec = importlib.util.spec_from_file_location("gif_tools", path)
"""

import os
import shutil
import subprocess  # nosec B404 - runs ImageMagick and xdotool with fixed arguments
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

FRAME_MS = 100
MAX_HOLD = 250  # longest frame in 1/100 s
mw = Gui.getMainWindow()


class Recorder:
    """Grabs the screen every FRAME_MS. `crop` (global QRect) records only that
    part; `width` is the width of the GIF."""

    def __init__(self, width=960, crop=None):
        self.width = width
        self.crop = crop  # change it (or pan()) to move the camera; keep the aspect ratio
        self.folder = tempfile.mkdtemp(prefix="nyroui-gif-")
        self.frames = []  # (path, timestamp)
        self.caption = ""
        self.clicks = []  # (global point, timestamp)
        self._last = None
        self._timer = QtCore.QTimer()
        self._timer.timeout.connect(self.grab)

    def start(self):
        self._timer.start(FRAME_MS)

    def stop(self):
        self._timer.stop()
        self.grab()

    def click(self, point):
        self.clicks.append((QtCore.QPoint(point), time.monotonic()))

    def grab(self):
        screen = QtGui.QGuiApplication.primaryScreen()
        image = screen.grabWindow(0).toImage()
        origin = QtCore.QPoint(0, 0)
        if self.crop is not None:
            image = image.copy(self.crop)
            origin = self.crop.topLeft()
        scale = self.width / image.width()
        image = image.scaledToWidth(self.width, QtCore.Qt.TransformationMode.SmoothTransformation)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        for point, at in self.clicks:
            age = now - at
            if age < 0.5:
                local = point - origin
                painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 255, int(255 * (1 - age / 0.5))), 3))
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QtCore.QPointF(local.x() * scale, local.y() * scale), 8 + 22 * age, 8 + 22 * age)
        self._pointer(painter, (QtGui.QCursor.pos() - origin) * scale)
        if self.caption:
            self._caption(painter, image.rect())
        painter.end()
        if self._last is not None and image == self._last[0]:
            return  # unchanged: the previous frame just lasts longer
        path = os.path.join(self.folder, "%05d.png" % len(self.frames))
        image.save(path)
        self.frames.append((path, now))
        self._last = (image,)

    @staticmethod
    def _pointer(painter, at):
        arrow = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in
                                 ((0, 0), (0, 17), (4.5, 13), (8, 20), (10.5, 19), (7.5, 12), (13, 12))])
        painter.save()
        painter.translate(at)
        painter.setPen(QtGui.QPen(QtGui.QColor("black"), 1.2))
        painter.setBrush(QtGui.QColor("white"))
        painter.drawPolygon(arrow)
        painter.restore()

    def _caption(self, painter, rect):
        font = QtGui.QFont(mw.font())
        font.setPixelSize(17)
        font.setBold(True)
        painter.setFont(font)
        metrics = QtGui.QFontMetrics(font)
        width = metrics.horizontalAdvance(self.caption) + 36
        box = QtCore.QRectF((rect.width() - width) / 2, rect.height() - 70, width, 36)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(20, 24, 30, 225))
        painter.drawRoundedRect(box, 18, 18)
        painter.setPen(QtGui.QColor("white"))
        painter.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, self.caption)

    def write_gif(self, out):
        args = ["convert", "-loop", "0"]
        for index, (path, at) in enumerate(self.frames):
            following = self.frames[index + 1][1] if index + 1 < len(self.frames) else at + 2.5
            # Long waits (loading) are shortened; captions stay readable.
            args += ["-delay", str(min(MAX_HOLD, max(2, round((following - at) * 100)))), path]
        args += ["-layers", "Optimize", out]
        subprocess.run(args, check=True)  # nosec B603 - fixed program, own files
        shutil.rmtree(self.folder, ignore_errors=True)


# --- input helpers (generators: each yield is a pause in ms) ----------------------------------

def glide(target, ms=600):
    start = QtGui.QCursor.pos()
    steps = max(1, ms // 20)
    for step in range(1, steps + 1):
        t = step / steps
        t = t * t * (3 - 2 * t)  # ease in and out
        QtGui.QCursor.setPos(start + (target - start) * t)
        yield 20


def pan(rec, target, ms=700):
    """Moves the recorded area smoothly to `target` (same aspect ratio)."""
    start = QtCore.QRect(rec.crop)
    steps = max(1, ms // 40)
    for step in range(1, steps + 1):
        t = step / steps
        t = t * t * (3 - 2 * t)
        rec.crop = QtCore.QRect(round(start.x() + (target.x() - start.x()) * t),
                                round(start.y() + (target.y() - start.y()) * t),
                                round(start.width() + (target.width() - start.width()) * t),
                                round(start.height() + (target.height() - start.height()) * t))
        yield 40
    rec.crop = QtCore.QRect(target)


def xdo(*args):
    """Real mouse buttons through the X server: FreeCAD's overlay and the
    rollback drag look at the actual button state."""
    subprocess.run(["xdotool", *args], check=True)  # nosec B603 B607 - fixed program


def click(rec, widget, local, double=False):
    target = widget.mapToGlobal(local)
    yield from glide(target)
    yield 150
    rec.click(target)
    xdo("click", "--repeat", "2" if double else "1", "--delay", "80", "1")


def visible(cls, name=None, text=None):
    for widget in mw.findChildren(cls, name) if name else mw.findChildren(cls):
        if widget.isVisible() and (text is None or widget.text() == text):
            return widget
    return None


def finish():
    from freecad.NyroUI import mode
    if mode.instance().is_active:
        mode.instance().deactivate()
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtWidgets.QApplication.instance().quit()


def run(steps):
    """Runs a generator of pauses on the event loop; quits FreeCAD at the end."""
    try:
        pause = next(steps)
    except StopIteration:
        finish()
        return
    except Exception:  # stop instead of hanging; the trace is in the log
        import traceback
        traceback.print_exc()
        finish()
        return
    QtCore.QTimer.singleShot(pause, lambda: run(steps))
