# SPDX-License-Identifier: MIT
# Parameter card: the card's "Parameters" page lists the variables of a
# variable set and the aliased cells of a spreadsheet, with users in the
# tooltip and unused ones dimmed. Editing a value recomputes the model and is
# one undo step, "=..." sets an expression, Up steps by one, a parameter added
# through the core shows up, a task switches the card to Tasks and back.
# Expected log: lines without ERR. Needs the overlay (default).
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","params"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def header_button(text):
    h=mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader")
    return next((b for b in h.findChildren(QtWidgets.QToolButton) if b.text()==text), None) if h else None
def view(): return mw.findChild(QtWidgets.QWidget,"NyroUIParameterView")
def tree(): return mw.findChild(QtWidgets.QTreeWidget,"NyroUIParameterTree")
def rows():
    t=tree(); out=[]
    for i in range(t.topLevelItemCount()):
        h=t.topLevelItem(i)
        for j in range(h.childCount()): out.append((h.text(0), h.child(j).text(0), h.child(j).text(1), h.child(j)))
    return out
def row(name): return next(r for r in rows() if r[1]==name)
def editor():
    eds=[e for e in tree().findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    return eds[-1] if eds else None
def edit(name, text, key=QtCore.Qt.Key_Return):
    item=row(name)[3]; t=tree(); t.setCurrentItem(item); t.editItem(item,1)
    QtWidgets.QApplication.processEvents()
    ed=editor()
    ed.setText(text) if text is not None else None
    QTest.keyClick(ed, key)
    QtWidgets.QApplication.processEvents()
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T")
    vs=doc.addObject("App::VarSet","Params"); vs.Label="Params"
    vs.addProperty("App::PropertyLength","Wall","Base","Wall thickness"); vs.Wall=2
    vs.addProperty("App::PropertyLength","Spare","Base"); vs.Spare=1
    sh=doc.addObject("Spreadsheet::Sheet","Sheet"); sh.set("B1","30 mm"); sh.setAlias("B1","width")
    box=doc.addObject("Part::Box","Box"); box.setExpression("Height","Params.Wall * 3"); box.setExpression("Width","Sheet.width")
    doc.recompute()
    Gui.activeDocument().activeView().viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
def s1():
    b=header_button("ƒx"); expect("header button", b is not None and b.toolTip()=="Parameters", b.toolTip() if b else None)
    b.click()
def s2():
    v=view(); expect("page shown", v is not None and v.isVisible())
    r=[(a,b,c) for a,b,c,_i in rows()]
    expect("rows", ("Params","Spare","1,00 mm") in r and ("Params","Wall","2,00 mm") in r and ("Sheet","width","30,00 mm") in r, str(r))
    tip=row("Wall")[3].toolTip(0); expect("users tooltip", "Box.Height" in tip, tip.replace("\n"," | "))
    expect("unused dimmed", row("Spare")[3].foreground(0).color()!=row("Wall")[3].foreground(0).color())
    shot("list")
    edit("Wall","4 mm")
def s3():
    box=App.ActiveDocument.Box
    expect("edit recomputes", abs(box.Height.Value-12)<1e-6, str(box.Height))
    App.ActiveDocument.undo(); App.ActiveDocument.recompute()
    expect("one undo step", abs(App.ActiveDocument.Params.Wall.Value-2)<1e-6, str(App.ActiveDocument.Params.Wall))
def s4():
    edit("Spare","=Wall * 2")
def s5():
    r=row("Spare"); expect("expression", r[2].startswith("ƒ") and "4,00" in r[2], r[2])
    edit("width", None, QtCore.Qt.Key_Up)  # opens with "30,00 mm", Up -> 31
def s6():
    ed=editor()
    if ed is not None: QTest.keyClick(ed, QtCore.Qt.Key_Escape)
    box=App.ActiveDocument.Box
    expect("up steps sheet value", abs(box.Width.Value-31)<1e-6, str(box.Width))
    edit("Wall","abc")
def s7():
    st=[l for l in view().findChildren(QtWidgets.QLabel) if l.isVisible() and "Wall:" in l.text()]
    expect("error shown", bool(st), st[0].text() if st else "")
    from freecad.NyroUI.core import parameters
    parameters.add(App.ActiveDocument, "Depth", "App::PropertyLength", "7 mm")
def s8():
    expect("added parameter listed", any(r[1]=="Depth" and "7,00" in r[2] for r in rows()), str([r[1] for r in rows()]))
    shot("edited")
    Gui.Control.showDialog(_Panel())
def s9():
    t=next((b for b in mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader").findChildren(QtWidgets.QToolButton) if b.isChecked()), None)
    expect("task switches", t is not None and t.text()=="Tasks", t.text() if t else None)
    Gui.Control.closeDialog()
def s10():
    t=next((b for b in mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader").findChildren(QtWidgets.QToolButton) if b.isChecked()), None)
    expect("back to parameters", t is not None and t.text()=="ƒx" and view().isVisible(), t.text() if t else None)
def s_end():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    QtCore.QTimer.singleShot(500, s_quit)
def s_quit():
    expect("off", view() is None)
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
class _Panel:
    def __init__(self): self.form=QtWidgets.QLabel("task")
    def accept(self): return True
    def reject(self): return True
_steps=[s0,s1,s2,s3,s4,s5,s6,s7,s8,s9,s10,s_end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
