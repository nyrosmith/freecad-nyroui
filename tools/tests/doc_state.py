# SPDX-License-Identifier: MIT
# Undo/Redo tooltips name the step (without FreeCAD's own HTML tooltip), the
# Save button marks unsaved changes (also after switching documents),
# "Copy diagnostics" fills the clipboard. Run with an English UI.
# Env: TAG (default "ux"), NYROUI_TEST_OUT.
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","ux"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def shot(n, h=None):
    app.processEvents(); img=mw.grab(); (img.copy(0,0,img.width(),h) if h else img).save(OUT+TAG+"_"+n+".png")
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def check(ok, m): log(("ok  " if ok else "ERR ")+m)
def ui(): from freecad.NyroUI import mode; return mode.instance()
def bar(): return mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
def qa(cid):
    from freecad.NyroUI.components.ribbon.buttons import CommandButton
    return [b for b in bar().findChildren(CommandButton) if b.command_id==cid and b.isVisible()][0]
def tip(b):
    p=b.rect().center()
    app.sendEvent(b, QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, p, b.mapToGlobal(p)))
    QtWidgets.QToolTip.hideText(); return b.toolTip()
def modified():
    from freecad.NyroUI.core import mainwindow; return mainwindow.document_modified()
s=[]
def s0():
    if not ui().is_active: ui().activate()
    App.newDocument("A"); g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
s.append(s0)
# 1. Undo/Redo tooltips
def a1():
    log("undo tip empty doc: %s" % tip(qa("Std_Undo")))
    d=App.ActiveDocument; d.openTransaction("Make Box"); d.addObject("Part::Box","Box"); d.commitTransaction(); d.recompute()
    t=tip(qa("Std_Undo")); log("undo tip: %s" % t); check("Undo: Make Box" in t, "undo tooltip names the step")
    check("<p" not in t and t.count("<b>") == 1, "tooltip without FreeCAD's own HTML (title once)")
    d.undo(); t=tip(qa("Std_Redo")); log("redo tip: %s" % t); check("Redo: Make Box" in t, "redo tooltip names the step")
    d.redo()
s.append(a1)
# 2. Save button marks unsaved changes, follows the active document
def a2():
    t=tip(qa("Std_Save")); check(modified() and "Unsaved changes" in t, "save: modified, tooltip %r" % t)
    shot("2_modified", 60)
    App.newDocument("B")
s.append(a2)
def a3():
    t=tip(qa("Std_Save")); check(not modified() and "Unsaved" not in t, "save: new document not modified")
    shot("3_clean", 60)
    Gui.getDocument("A").ActiveView  # noqa
    mdi=mw.findChild(QtWidgets.QMdiArea)
    for sw in mdi.subWindowList():
        if "A" in sw.windowTitle().split(" ")[0]: mdi.setActiveSubWindow(sw)
s.append(a3)
def a4():
    check(modified(), "save: back on document A, modified again")
    App.closeDocument("B")
s.append(a4)
# 3. Copy diagnostics
def a5():
    app.clipboard().setText("")
    Gui.runCommand("NyroUI_CopyDiagnostics")
    text=app.clipboard().text(); log("diagnostics:\n"+text)
    check(text.startswith("Nyro UI ") and "unknown" not in text.splitlines()[0] and "FreeCAD 26" in text and "Settings:" in text, "diagnostics text")
s.append(a5)
def end():
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
