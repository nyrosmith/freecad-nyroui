# SPDX-License-Identifier: MIT
# What's This on ribbon buttons: every command button carries the What's This
# text and status tip of its FreeCAD action, and a click on a button in What's
# This mode (Shift+F1) opens the help page of that command.
# Env: TAG (default "wt"), NYROUI_TEST_OUT.
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","wt"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def bar(): return mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
def tabbtn(n): return [b for b in bar().findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()==n][0]
def buttons():
    from freecad.NyroUI.components.ribbon.buttons import CommandButton
    return [b for b in bar().findChildren(CommandButton) if b.isVisible()]
opened=[]
s=[]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    App.newDocument("T"); g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    # record the help page instead of opening a browser
    try:
        import Help
        Help.show=lambda page, *a, **k: opened.append(page)
        log("Help module patched")
    except ImportError:
        log("Help module not available")
s.append(s0)
s.append(lambda: tabbtn("Solid").click())
# 1. every visible button mirrors What's This and status tip of its action
def a1():
    bad=[]
    for b in buttons():
        a=b._current
        if b.whatsThis()!=(a.whatsThis() or b.command_id) or b.statusTip()!=a.statusTip():
            bad.append("%s wt=%r/%r st=%r/%r" % (b.command_id, b.whatsThis(), a.whatsThis(), b.statusTip(), a.statusTip()))
    log("buttons checked: %d" % len(buttons()))
    for x in bad: log("ERR %s" % x)
s.append(a1)
# 2. Shift+F1, then click the Pad button: FreeCAD opens the help page
def a2():
    pad=[b for b in buttons() if b.command_id=="PartDesign_Pad"][0]
    Gui.runCommand("Std_WhatsThis")
    log("whats this mode: %s" % QtWidgets.QWhatsThis.inWhatsThisMode())
    p=QtCore.QPointF(pad.rect().center())
    for t in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        app.sendEvent(pad, QtGui.QMouseEvent(t, p, QtCore.QPointF(pad.mapToGlobal(p.toPoint())), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier))
s.append(a2)
def a3():
    log("help opened: %s" % opened)
    log("whats this mode after click: %s" % QtWidgets.QWhatsThis.inWhatsThisMode())
    if not any("PartDesign_Pad" in str(p) for p in opened): log("ERR help page for PartDesign_Pad not opened")
    if QtWidgets.QWhatsThis.inWhatsThisMode(): QtWidgets.QWhatsThis.leaveWhatsThisMode()
s.append(a3)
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
