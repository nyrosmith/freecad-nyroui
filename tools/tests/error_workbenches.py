# SPDX-License-Identifier: MIT
# Error hints beyond PartDesign: runs tools/error_zoo.py and steps through the
# pill of every zoo document, checking the plain text of each cause; "Go to B1"
# opens the sheet at B1; a link into a moved file is linked again (fixes.relink,
# without the file dialog). Expected log: lines without ERR.
import os, glob, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","wb"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
ZOO=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "error_zoo.py")
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    app.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def error_pill():
    return next((w for w in mw.findChildren(QtWidgets.QFrame,"NyroUIHud") if w.isVisible() and w.y() < 100), None)
def pill_text():
    w=error_pill()
    return " ".join(c.text() for c in w.findChildren(QtWidgets.QWidget) if hasattr(c,"text") and c.isVisible()) if w else None
def button(prefix):
    w=error_pill()
    return next((b for b in w.findChildren(QtWidgets.QToolButton) if b.text().startswith(prefix) and b.isVisible()), None) if w else None
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def activate(name):
    for sub in mw.findChild(QtWidgets.QMdiArea).subWindowList():
        if sub.windowTitle().startswith(name) and sub.widget().metaObject().className()=="Gui::View3DInventor":
            mw.findChild(QtWidgets.QMdiArea).setActiveSubWindow(sub); break
    app.processEvents()
def all_texts():
    texts=[]
    t=pill_text()
    if t is None: return texts
    count=int(t.split("/")[-1].split()[0]) if "/" in t and t.split("/")[-1].split()[0].isdigit() else 1
    for _i in range(count):
        texts.append(pill_text() or "")
        nxt=button("›")
        if nxt is None: break
        nxt.click(); app.processEvents()
    return texts
EXPECTED={
    "Zoo_PartDesign": ["Too large for its edges", "not closed", "names something that does not exist", "Reference lost",
                       "redundant constraints", "contradict", "axis crosses the sketch", "hole centers",
                       "No face chosen", "zero or too small", "all closed, or all open", "Changes nothing", "after “Change Radius”"],
    "Zoo_Part": ["zero or too small", "input is missing", "offset is too large", "all closed, or all open",
                 "at least two sections", "no path", "axis cross the profile", "Too large for its edges", "No edges chosen",
                 "Reference lost"],
    "Zoo_Spreadsheet": ["Cells of the spreadsheet have errors", "Use width"],
    "Zoo_Draft": ["input is missing"],
    "Zoo_Assembly": ["Face99 of Second no longer exists"],
    "Zoo_Links": ["linked file cannot be found"],
}
s=[]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    exec(compile(open(ZOO).read(), ZOO, "exec"), {"__name__": "zoo"})
s.append(s0)
def check(name):
    def step():
        activate(name); app.processEvents()
        texts=all_texts()
        for t in texts: log("   %s: %s" % (name, t))
        for want in EXPECTED[name]:
            expect("%s has '%s'" % (name, want), any(want in t for t in texts))
        shot(name)
    return step
for _n in EXPECTED: s.append(check(_n))
def s_cells():
    activate("Zoo_Spreadsheet")
    t=pill_text()
    while t is not None and "Cells" not in t and button("›") is not None:
        button("›").click(); t=pill_text()
    go=button("Go to")
    expect("cells named", t is not None and "B1: division by zero" in t and "(+1 more)" in t and go is not None, t)
    if go is not None: go.click()
s.append(s_cells)
def s_cells2():
    v=Gui.ActiveDocument.ActiveView
    expect("sheet open at B1", hasattr(v,"currentIndex") and v.currentIndex()=="B1", getattr(v,"currentIndex",lambda:"-")())
s.append(s_cells2)
def s_relink():
    from freecad.NyroUI.core import fixes
    doc=App.getDocument("Zoo_Links"); link=doc.LinkToLib
    path=glob.glob(os.path.join(os.path.dirname(doc.FileName),"Lib_moved.FCStd"))[0]
    ok=fixes.relink(link, path, "Box")
    expect("relinked", ok and "Invalid" not in link.State and link.LinkedObject is not None, str(link.State))
s.append(s_relink)
def s_end():
    activate("Zoo_Links")
    expect("pill gone after relink", error_pill() is None, pill_text())
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(s_end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
