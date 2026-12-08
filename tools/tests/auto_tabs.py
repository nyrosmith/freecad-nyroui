# SPDX-License-Identifier: MIT
import os
import FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"
mw=Gui.getMainWindow()
os.makedirs(OUT, exist_ok=True)
def log(m): open(OUT+"t11_log.txt","a").write(m+"\n")
def shot(n): QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).copy(0,0,1366,130).save(OUT+"t11_%s.png"%n)
def tabs():
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    return [(b.text(), b.isChecked()) for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.isVisible()]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height()); App.newDocument("T")
def s1(): Gui.activateWorkbench("DraftWorkbench")
def s2(): log("draft tabs %s" % tabs()); shot("draft"); Gui.activateWorkbench("MeshWorkbench")
def s3():
    from freecad.NyroUI import mode
    r=mode.instance().active_component("ribbon")
    log("active wb %s auto=%s ctx=%s" % (Gui.activeWorkbench().name(), r._auto_tab and r._auto_tab.id, r._context_tab))
    log("mesh tabs %s" % tabs()); shot("mesh"); Gui.activateWorkbench("PartDesignWorkbench")
def s4(): log("back tabs %s" % tabs()); App.closeDocument("T"); QtWidgets.QApplication.instance().quit()
st=[s0,s1,s2,s3,s4]
def run(i=0):
    if i<len(st):
        try: st[i]()
        except Exception:
            import traceback; log(traceback.format_exc())
        QtCore.QTimer.singleShot(3000, lambda: run(i+1))
QtCore.QTimer.singleShot(4000, run)
