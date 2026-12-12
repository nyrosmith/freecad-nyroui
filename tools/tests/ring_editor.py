# SPDX-License-Identifier: MIT
# Ring editor tree: a row opens its ring, muted rows show what opens instead
# (read-only) and get an own ring, special cases are inserted where they open,
# a shared ring is only taken out of one workbench, a workbench without rings
# shows and keeps its automatic rings, OK saves. Also: the ring menu builds
# automatic rings for such a workbench. English UI, default ring layout.
# Env: TAG (default "re"), NYROUI_TEST_OUT.
import os, json, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","re"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def check(ok, m): log(("ok  " if ok else "ERR ")+m)
ed=None
def find(scope_title, row_prefix, special_prefix=None):
    t=ed.tree
    for i in range(t.topLevelItemCount()):
        top=t.topLevelItem(i)
        if top.text(0)!=scope_title: continue
        for j in range(top.childCount()):
            row=top.child(j)
            if not row.text(0).lstrip("⚠ ").startswith(row_prefix): continue
            if special_prefix is None: return row
            for k in range(row.childCount()):
                if row.child(k).text(0).lstrip("⚠ ").startswith(special_prefix): return row.child(k)
def click(item):
    t=ed.tree; item.parent() and item.parent().setExpanded(True)
    p=item
    while p.parent(): p.parent().setExpanded(True); p=p.parent()
    t.scrollToItem(item); app.processEvents(); p=t.visualItemRect(item).center()
    for ty in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        app.sendEvent(t.viewport(), QtGui.QMouseEvent(ty, QtCore.QPointF(p), QtCore.QPointF(t.viewport().mapToGlobal(p)),
                      QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier))
def ids(): return [c.id for c in ed._layout.contexts]
s=[]
def s0():
    from freecad.NyroUI import mode
    from freecad.NyroUI.components.ringmenu import component
    component.store().reset()
    if not mode.instance().is_active: mode.instance().activate()
    Gui.activateWorkbench("PartDesignWorkbench"); App.newDocument("A")
s.append(s0)
def a1():
    global ed
    from freecad.NyroUI.prefs.ring_editor import RingEditor
    ed=RingEditor(mw); ed.show()
s.append(a1)
def a2():
    check(ed.ring_title.text()=="Part Design  ›  Nothing selected", "starts at the current situation: %r" % ed.ring_title.text())
    check(ed._context is not None and not ed.banner.isVisible(), "own ring is editable, no banner")
    ed.grab().save(OUT+TAG+"_start.png")
    click(find("Sketcher", "Object selected", "Sketch selected"))
s.append(a2)
def a3():
    check(ed._context is not None and ed._context.id=="sketch", "a click on a special case opens it")
    check("Part Design" in ed.note.text(), "shared ring names the other workbench: %r" % ed.note.text())
    ed.remove_button.click(); app.processEvents()
    ring=next(c for c in ed._layout.contexts if c.id=="sketch")
    check(ring.workbenches==["PartDesignWorkbench"], "Remove under Sketcher keeps it for Part Design: %s" % ring.workbenches)
    ed._step(-1)
    check(next(c for c in ed._layout.contexts if c.id=="sketch").workbenches==["PartDesignWorkbench","SketcherWorkbench"], "undo restores")
    click(find("Part Design", "Vertex selected"))
s.append(a3)
def a4():
    row=find("Part Design", "Vertex selected")
    check("Every workbench" in row.text(0), "muted row names the source: %r" % row.text(0))
    check(ed._context is None and ed.banner.isVisible() and ed.preview._read_only, "muted row is read-only with banner")
    ed.grab().save(OUT+TAG+"_muted.png")
    n=len(ids()); ed._make_own("copy")
    from freecad.NyroUI.prefs import ring_tree as rt
    own=rt.own_ring(ed._layout,"PartDesignWorkbench","vertex")
    check(len(ids())==n+1 and own is not None and rt.winner(ed._layout,own,"PartDesignWorkbench") is own, "own ring for the muted row opens there")
    check(ed._context is own and not ed.preview._read_only, "own ring is now edited")
    ed._step(-1)
    check(rt.own_ring(ed._layout,"PartDesignWorkbench","vertex") is None, "undo makes it muted again")
    a=find("Assembly","Face selected")
    check(a is not None and "Any selection" in a.text(0), "Assembly face row points to its catch-all: %r" % (a and a.text(0)))
    click(find("Part", "Object selected"))
s.append(a4)
def a5():
    from freecad.NyroUI.prefs import ring_tree as rt
    ed._create_special({"selection":"object","object_types":["Part::Feature"],"max_count":1}, True)
    new=ed._context; L=ids()
    check(new is not None and L.index(new.id) < L.index("part_object"), "special case goes before the situation's own ring")
    check(rt.winner(ed._layout,new,"PartWorkbench") is new, "the new special case opens")
    n=len(ids()); ed._create_special({"selection":"object","object_types":["Part::Feature"],"max_count":1}, True)
    check(len(ids())==n, "a duplicate is not created again")
    ed._add_workbench("MeshWorkbench")
s.append(a5)
def a6():
    row=find("Mesh", "Nothing selected")
    check(row is not None and "automatic" in row.text(0), "workbench without rings shows its automatic ring: %r" % (row and row.text(0)))
    check(bool(ed.preview._items), "automatic ring is previewed")
    ed.grab().save(OUT+TAG+"_automatic.png")
    click(find("Mesh", "Face selected")); app.processEvents()
    ed._make_own("empty")
    from freecad.NyroUI.prefs import ring_tree as rt
    kept=[rt.own_ring(ed._layout,"MeshWorkbench",k) for k in ("none","object","face")]
    check(all(r is not None for r in kept) and kept[0].items, "first own ring keeps the automatic ones as own rings")
    ed._save()
s.append(a6)
def a7():
    from freecad.NyroUI.components.ringmenu import component, model
    from freecad.NyroUI.core.context import Situation
    st=component.store(); data=json.load(open(st.user_path))
    check(any(c.get("workbenches")==["MeshWorkbench"] for c in data["contexts"]), "OK saves")
    lay=model.parse(component.store().load())
    st.reset(); lay=model.parse(st.load())
    auto=component.automatic_contexts("MeshWorkbench")
    ring=lay.context_for(Situation(workbench="MeshWorkbench"), auto)
    check(ring is not None and ring.id.startswith("auto:"), "ring menu: Mesh without rings gets the automatic ring")
    ring=lay.context_for(Situation(workbench="MeshWorkbench", selection="face", count=1), auto)
    check(ring is not None and ring.id=="face", "ring menu: a face in Mesh still gets the general face ring")
    ring=lay.context_for(Situation(workbench="PartDesignWorkbench"), component.automatic_contexts("PartDesignWorkbench"))
    check(ring is not None and ring.id=="pd_general", "ring menu: a workbench with rings gets no automatic ring")
s.append(a7)
def end():
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
