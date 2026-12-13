# SPDX-License-Identifier: MIT
# Preferences dialog: the group "Nyro UI" has the pages General, Ribbon and
# Ring menu in this order; the gear opens General, "Ribbon settings..." in the
# ribbon's context menu opens Ribbon; OK applies the settings exactly once.
# Screenshots of the three pages. Env: TAG (default "prefs"), NYROUI_TEST_OUT.
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","prefs"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
B={}
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def dialog():
    w=app.activeModalWidget()
    return w if w is not None and w.metaObject().className()=="Gui::Dialog::DlgPreferencesImp" else None
def current_page(d):
    stack=[s for s in d.findChildren(QtWidgets.QStackedWidget) if s.isVisible() and s.currentWidget() is not None]
    titles=[s.currentWidget().windowTitle() for s in stack if s.currentWidget().windowTitle()]
    return titles
def page_titles(d):
    """Titles of the pages in the Nyro UI group, in tree order."""
    for view in d.findChildren(QtWidgets.QAbstractItemView):
        model=view.model()
        if model is None: continue
        for r in range(model.rowCount()):
            idx=model.index(r,0)
            if idx.data()=="Nyro UI":
                return [model.index(c,0,idx).data() for c in range(model.rowCount(idx))]
    return None
def check(expected, name, then):
    def f():
        d=dialog()
        if d is None: log("ERR %s: no preferences dialog" % name); return
        d.grab().save(OUT+TAG+"_"+name+".png")
        log("%s: group pages %s, shown %s" % (name, page_titles(d), current_page(d)))
        if expected not in current_page(d): log("ERR %s: expected page %r" % (name, expected))
        then(d)
    return f
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    App.newDocument("T"); g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
def s1():
    # Gear at the top right
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    gear=[b for b in bar.findChildren(QtWidgets.QToolButton) if b.toolTip()=="Nyro UI settings"][0]
    QtCore.QTimer.singleShot(1500, check("General", "gear", lambda d: d.reject()))
    gear.click()
def s2():
    # Context menu -> Ribbon settings...
    page=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon").body.currentWidget()
    def pick():
        m=app.activePopupWidget(); log("context menu: %s" % [a.text() for a in m.actions()])
        # Chosen like a user does: the ribbon acts on what the menu returns.
        act=[a for a in m.actions() if a.text()=="Ribbon settings..."][0]; m.setActiveAction(act); QTest.keyClick(m, QtCore.Qt.Key_Return)
    QtCore.QTimer.singleShot(600, pick)
    QtCore.QTimer.singleShot(2100, check("Ribbon", "context", lambda d: d.reject()))
    local=QtCore.QPoint(page.width()-50, 40)
    app.sendEvent(page, QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, local, page.mapToGlobal(local)))
def s3():
    # Ring menu page, then OK: settings applied exactly once
    from freecad.NyroUI import mode
    ui=mode.instance(); B["reloads"]=0; orig=ui.reload
    def counting():
        B["reloads"]+=1; orig()
    ui.reload=counting; B["orig"]=orig
    QtCore.QTimer.singleShot(1500, check("Ring menu", "ring", lambda d: d.accept()))
    Gui.showPreferences("Nyro UI", 2)
def s4():
    from freecad.NyroUI import mode
    log("reloads after OK: %d" % B["reloads"])
    if B["reloads"]!=1: log("ERR expected exactly one reload")
    mode.instance().reload=B["orig"]
    log("still active: %s" % mode.instance().is_active)
def end():
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
_steps=[s0,s1,s2,s3,s4,end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(3500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
