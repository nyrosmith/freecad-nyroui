# SPDX-License-Identifier: MIT
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","theme"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def dump_all(path="User parameter:BaseApp/Preferences"):
    res={}
    g=App.ParamGet(path)
    for k,n,v in g.GetContents() or []:
        if n in ("MainWindowState","Geometry","Maximized","WindowStateRestored","StatusBar"): continue
        res[(path,k,n)]=v
    for sub in g.GetGroups():
        res.update(dump_all(path+"/"+sub))
    return res
def dump():
    return dump_all()
B={}
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().deactivate()
def s1():
    B["off"]=dump(); log("stylesheet len off %d" % len(QtWidgets.QApplication.instance().styleSheet()))
    from freecad.NyroUI.core import settings
    settings.set_theme(os.environ.get("VARIANT","auto")); settings.set_overlay_enabled(os.environ.get("OVERLAY","1")=="1")
    from freecad.NyroUI import mode; mode.instance().activate()
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body"); body.newObject("PartDesign::AdditiveBox","Box"); doc.recompute()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    Gui.SendMsgToActiveView("ViewFit"); Gui.activeDocument().activeView().viewIsometric()
def s2():
    shot("on"); log("palette dark=%s" % __import__("freecad.NyroUI.core.palette",fromlist=["x"]).current().is_dark)
    Gui.Selection.addSelection("T","Body","Box.Face6")
    from freecad.NyroUI.prefs.page import NyroUIPreferencesPage
    p=NyroUIPreferencesPage(); p.loadSettings(); p.form.resize(620,820); p.form.show(); p.form.move(80,180); B["p"]=p
def s3():
    shot("prefs"); B["p"].form.hide()
    from freecad.NyroUI import mode; mode.instance().deactivate()
def s4():
    after=dump()
    diff=[(k,B["off"].get(k),after.get(k)) for k in set(B["off"])|set(after) if B["off"].get(k)!=after.get(k)]
    log("param diff after off: %s" % diff)
    shot("off")
    # The property editor rows must not keep theme colours after switching off.
    eds=[w for w in QtWidgets.QApplication.instance().allWidgets() if w.metaObject().className()=="Gui::PropertyEditor::PropertyEditor"]
    log("property editor itemBackground: %s" % [e.property("itemBackground") for e in eds])
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(3000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
