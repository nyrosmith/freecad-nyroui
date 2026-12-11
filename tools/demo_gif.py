# SPDX-License-Identifier: MIT
"""Records the README demo (docs/images/demo.gif): FreeCAD's start page, the
PartDesign example opened in the classic interface, Nyro UI switched on and a
few highlights.

Run inside FreeCAD under a virtual X server with a fresh profile (first start
dialog, no notifications), Nyro UI switched off:

    tools/tests/reset_profile.sh
    tools/tests/run.sh tools/tests/setup_no_notifications.py
    tools/tests/run.sh tools/demo_gif.py 1280x800

Frames are drawn with a mouse pointer and captions and joined with
ImageMagick (`convert`). Environment: NYROUI_DEMO_OUT = output file.
"""

import os
import shutil
import subprocess  # nosec B404 - runs ImageMagick on our own frames
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ.get("NYROUI_DEMO_OUT", os.path.join(os.getcwd(), "docs", "images", "demo.gif"))
WIDTH = 960  # width of the GIF
FRAME_MS = 100
MAX_HOLD = 250  # longest frame in 1/100 s
mw = Gui.getMainWindow()


# --- recording ------------------------------------------------------------------------------

class Recorder:
    def __init__(self):
        self.folder = tempfile.mkdtemp(prefix="nyroui-demo-")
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
        scale = WIDTH / image.width()
        image = image.scaledToWidth(WIDTH, QtCore.Qt.TransformationMode.SmoothTransformation)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        for point, at in self.clicks:
            age = now - at
            if age < 0.5:
                painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 255, int(255 * (1 - age / 0.5))), 3))
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QtCore.QPointF(point.x() * scale, point.y() * scale), 8 + 22 * age, 8 + 22 * age)
        self._pointer(painter, QtGui.QCursor.pos() * scale)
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

    def write_gif(self):
        args = ["convert", "-loop", "0"]
        for index, (path, at) in enumerate(self.frames):
            following = self.frames[index + 1][1] if index + 1 < len(self.frames) else at + 2.5
            # Long waits (loading) are shortened; captions stay readable.
            args += ["-delay", str(min(MAX_HOLD, max(2, round((following - at) * 100)))), path]
        args += ["-layers", "Optimize", OUT]
        subprocess.run(args, check=True)  # nosec B603 - fixed program, own files
        shutil.rmtree(self.folder, ignore_errors=True)


rec = Recorder()


# --- input helpers (generators: each yield is a pause in ms) ----------------------------------

def glide(target, ms=600):
    start = QtGui.QCursor.pos()
    steps = max(1, ms // 20)
    for step in range(1, steps + 1):
        t = step / steps
        t = t * t * (3 - 2 * t)  # ease in and out
        QtGui.QCursor.setPos(start + (target - start) * t)
        yield 20


def xdo(*args):
    """Real mouse buttons through the X server: FreeCAD's overlay and the
    rollback drag look at the actual button state."""
    subprocess.run(["xdotool", *args], check=True)  # nosec B603 B607 - fixed program


def click(widget, local, double=False):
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


def gl_widget():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.view3d_mouse_widgets()[0]


def tree():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.model_trees()[0]


def rollback_handle():
    line = tree().findChild(QtWidgets.QWidget, "NyroUIRollbackLine")
    for _body, y, handle, _right in line._lines():
        return QtCore.QPoint(handle, y)
    return None


def drag_rollback(to_label):
    view = tree().viewport()
    start = rollback_handle()
    item = tree().findItems(to_label, QtCore.Qt.MatchFlag.MatchExactly | QtCore.Qt.MatchFlag.MatchRecursive)[0]
    end = QtCore.QPoint(start.x(), tree().visualItemRect(item).center().y() + 4)
    yield from glide(view.mapToGlobal(start))
    yield 200
    xdo("mousedown", "1")
    yield 100
    yield from glide(view.mapToGlobal(end), 900)
    yield 150
    xdo("mouseup", "1")


# --- the demo ---------------------------------------------------------------------------------

def prepare():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    if mode.instance().is_active:
        mode.instance().deactivate()
    settings.set_shortcut_help_shown(True)
    mw.setGeometry(QtGui.QGuiApplication.primaryScreen().geometry())
    done = visible(QtWidgets.QPushButton, text="Done")  # first start dialog
    if done is not None:
        done.click()
    # The start page lists this script as a recent file; show it without.
    recent = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    for kind, name, _value in recent.GetContents() or []:
        if name.startswith("MRU"):
            recent.RemString(name)
    for window in mw.findChildren(QtWidgets.QMdiSubWindow):
        if window.windowTitle().startswith("Start"):
            window.close()
    yield 1500
    Gui.runCommand("Start_Start")
    yield 2500
    QtGui.QCursor.setPos(mw.mapToGlobal(QtCore.QPoint(700, 250)))
    yield 500


def demo():
    yield from prepare()
    rec.start()
    rec.caption = "FreeCAD after start"
    yield 1500

    # Open the PartDesign example from the start page.
    cards = [v for v in mw.findChildren(QtWidgets.QAbstractItemView)
             if v.isVisible() and v.metaObject().className() == "StartGui::FileCardView"]
    examples = cards[-1]
    model = examples.model()
    index = next(model.index(r, 0) for r in range(model.rowCount())
                 if "PartDesignExample" in str(model.index(r, 0).data(QtCore.Qt.ItemDataRole.ToolTipRole)))
    scroll = examples.parentWidget()
    while scroll is not None and not isinstance(scroll, QtWidgets.QScrollArea):
        scroll = scroll.parentWidget()
    yield from glide(examples.viewport().mapToGlobal(examples.visualRect(index).center()) - QtCore.QPoint(0, 200))
    if scroll is not None:
        bar = scroll.verticalScrollBar()
        start, end = bar.value(), bar.maximum()
        for step in range(1, 16):
            bar.setValue(start + (end - start) * step // 15)
            yield 30
    yield 300
    yield from click(examples.viewport(), examples.visualRect(index).center())
    rec.caption = "The classic interface"
    yield 3000
    if App.ActiveDocument is None:  # the card did not open it
        App.openDocument(App.getResourceDir() + "examples/PartDesignExample.FCStd")
        yield 2000
    yield 2000

    # Switch Nyro UI on.
    rec.caption = "Ctrl+Shift+U: Nyro UI"
    yield 600
    Gui.runCommand("NyroUI_Toggle")
    yield 1500
    # The search loads the layout's workbenches on first focus; do it while
    # the interface is still switching, not during the search scene.
    search = visible(QtWidgets.QLineEdit, "NyroUISearch")
    search.setFocus()
    yield 1500
    search.clearFocus()
    yield 500

    rec.caption = "Ribbon with task tabs"
    for label in ("Sketch", "Solid"):
        yield from click(visible(QtWidgets.QAbstractButton, "NyroUITab", label), QtCore.QPoint(20, 10))
        yield 1200

    rec.caption = "Search every command"
    search = visible(QtWidgets.QLineEdit, "NyroUISearch")
    yield from click(search, QtCore.QPoint(40, search.height() // 2))
    yield 300
    for char in "chamfer":
        QTest.keyClick(search, char)
        yield 130
    yield 2200
    search.clear()
    search.clearFocus()
    yield 500

    rec.caption = "Ring menu at the cursor"
    view = gl_widget()
    face = QtCore.QPoint(view.width() // 2, view.height() // 2 + 140)
    yield from click(view, face)
    yield 500
    Gui.runCommand("NyroUI_RingMenu")
    yield 2200
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()
    Gui.Selection.clearSelection()
    yield 600

    rec.caption = "Roll back in the model tree"
    yield from drag_rollback("Revolution")
    yield 1800
    yield from drag_rollback("Groove002")
    yield 1000

    rec.caption = "Double-click a face to edit its feature"
    yield from click(view, face, double=True)
    yield 2500
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    if Gui.ActiveDocument and Gui.ActiveDocument.getInEdit():
        Gui.ActiveDocument.resetEdit()
    yield 1000

    rec.caption = "Nyro UI for FreeCAD"
    yield 2000
    rec.stop()
    rec.write_gif()


def finish():
    from freecad.NyroUI import mode
    if mode.instance().is_active:
        mode.instance().deactivate()
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtWidgets.QApplication.instance().quit()


def run(steps):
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


QtCore.QTimer.singleShot(5000, lambda: run(demo()))
