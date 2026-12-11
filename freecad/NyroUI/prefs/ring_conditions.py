# SPDX-License-Identifier: MIT
"""When a ring appears: labels, texts and ordering of the ring conditions.

Shared by the ring editor and its popovers. No editing state here.
"""

import FreeCADGui as Gui

from ..components.ringmenu import model
from ..core.i18n import QT_TRANSLATE_NOOP, translate

SKETCH = "Sketcher::SketchObject"
SKIPPED_WORKBENCHES = {"NoneWorkbench", "TestWorkbench"}

SELECTION_LABELS = {
    None: QT_TRANSLATE_NOOP("NyroUI", "Any"),
    "none": QT_TRANSLATE_NOOP("NyroUI", "Nothing selected"),
    "face": QT_TRANSLATE_NOOP("NyroUI", "Face"),
    "edge": QT_TRANSLATE_NOOP("NyroUI", "Edge"),
    "vertex": QT_TRANSLATE_NOOP("NyroUI", "Vertex"),
    "object": QT_TRANSLATE_NOOP("NyroUI", "Object"),
}
# What a new ring can react to, in the words of the "When" choice.
WHEN_CHOICES = (
    ({"selection": "none"}, QT_TRANSLATE_NOOP("NyroUI", "Nothing selected")),
    ({"selection": "face"}, QT_TRANSLATE_NOOP("NyroUI", "Face selected")),
    ({"selection": "edge"}, QT_TRANSLATE_NOOP("NyroUI", "Edge selected")),
    ({"selection": "vertex"}, QT_TRANSLATE_NOOP("NyroUI", "Vertex selected")),
    ({"selection": "object"}, QT_TRANSLATE_NOOP("NyroUI", "Object selected")),
    ({"edit_types": [SKETCH]}, QT_TRANSLATE_NOOP("NyroUI", "Editing a sketch")),
)
TYPE_LABELS = {
    "Sketcher::SketchObject": QT_TRANSLATE_NOOP("NyroUI", "Sketch"),
    "Part::Part2DObject": QT_TRANSLATE_NOOP("NyroUI", "2D profile"),
    "PartDesign::Body": QT_TRANSLATE_NOOP("NyroUI", "Body"),
    "PartDesign::Feature": QT_TRANSLATE_NOOP("NyroUI", "Feature"),
}
BODY_LABELS = (
    (None, QT_TRANSLATE_NOOP("NyroUI", "Any")),
    (True, QT_TRANSLATE_NOOP("NyroUI", "Yes")),
    (False, QT_TRANSLATE_NOOP("NyroUI", "No")),
)
# Standard commands that make no sense in a ring menu (offered nowhere in the editor).
# Std_DockOverlay* are excluded by prefix, see is_unsuitable().
UNSUITABLE = {
    # Help and info
    "Std_About", "Std_AboutQt", "Std_WhatsThis", "Std_HelpGroup", "Std_OnlineHelp", "Std_OnlineHelpWebsite",
    "Std_PythonHelp", "Std_DevHandbook", "Std_ReportBug", "Std_FreeCADDonation", "Std_FreeCADForum",
    "Std_FreeCADUserHub", "Std_FreeCADWebsite",
    # Tests and debugging
    "Std_Test1", "Std_Test2", "Std_Test3", "Std_Test4", "Std_Test5", "Std_Test6", "Std_TestCmdFuncs",
    "Std_TestConsoleOutput", "Std_TestProgress1", "Std_TestProgress2", "Std_TestProgress3", "Std_TestProgress4",
    "Std_TestProgress5", "Std_TestQM", "Std_TestReloadQM", "Std_MDITest1", "Std_MDITest2", "Std_MDITest3",
    "Std_ViewExample1", "Std_ViewExample2", "Std_ViewExample3", "Std_MacroAttachDebugger", "Std_ViewIvIssueCamPos",
    "Std_ReloadStyleSheet",
    # Application and windows
    "Std_Quit", "Std_RestartInSafeMode", "Std_DlgCustomize", "Std_DlgParameter", "Std_DlgPreferences",
    "Std_AddonMgr", "Std_AddonMgrPip", "Std_ActivateNextWindow", "Std_ActivatePrevWindow", "Std_CascadeWindows",
    "Std_TileWindows", "Std_CloseActiveWindow", "Std_CloseAllWindows", "Std_Windows", "Std_WindowsMenu",
    "Std_ViewStatusBar", "Std_ToolBarMenu", "Std_DockViewMenu", "Std_UserInterface", "Std_ToggleToolBarLock",
    "Std_ViewDock", "Std_ViewUndock", "Std_ViewDockUndockFullscreen", "Std_TreeSingleDocument",
    "Std_TreeMultiDocument",
    # Files and document
    "Std_New", "Std_Open", "Std_OpenGroup", "Std_RecentFiles", "Std_RecentMacros", "Std_SaveAs", "Std_SaveAll",
    "Std_SaveCopy", "Std_SaveGroup", "Std_Revert", "Std_MergeProjects", "Std_Import", "Std_Export", "Std_Print",
    "Std_PrintPreview", "Std_PrintPdf", "Std_ProjectInfo", "Std_OpenMacrosFolder", "Std_Workbench",
    # Tree view internals
    "Std_TreeDrag", "Std_TreePreSelection", "Std_TreeRecordSelection", "Std_TreeSyncPlacement",
    "Std_TreeSyncSelection", "Std_TreeSyncView", "Std_TreeViewActions", "Std_TreeCollapseDocument",
}


def is_unsuitable(command_id: str) -> bool:
    return command_id in UNSUITABLE or command_id.startswith("Std_DockOverlay")


def conditions(ring: model.RingContext) -> tuple:
    return (tuple(ring.edit_types), ring.selection, tuple(sorted(ring.object_types)),
            ring.min_count, ring.max_count, ring.active_body)


def specificity(ring: model.RingContext) -> int:
    """How narrow the conditions are; narrower rings must be checked first."""
    return (2 * bool(ring.edit_types) + bool(ring.object_types) + (ring.selection is not None)
            + (ring.min_count is not None) + (ring.max_count is not None) + (ring.active_body is not None))


def where_text(ring: model.RingContext) -> str:
    if not ring.workbenches:
        return translate("Appears in every workbench")
    return translate("Appears in %s") % ", ".join(workbench_title(w) for w in ring.workbenches)


def condition_text(ring: model.RingContext, with_scope: bool = True) -> str:
    parts = []
    if ring.workbenches and with_scope:
        parts.append(", ".join(workbench_title(w) for w in ring.workbenches))
    if ring.edit_types == [SKETCH]:
        parts.append(translate("Editing a sketch"))
    elif ring.edit_types:
        parts.append(translate("Editing: %s") % ", ".join(t.rsplit("::", 1)[-1] for t in ring.edit_types))
    labels = {
        "face": translate("Face selected"),
        "edge": translate("Edge selected"),
        "vertex": translate("Vertex selected"),
        "object": translate("Object selected"),
        "none": translate("Nothing selected"),
    }
    types = ", ".join(type_title(t) for t in ring.object_types)
    if ring.object_types and ring.selection in (None, "object"):
        # "Body selected" instead of "Object selected, Type: Body".
        parts.append(translate("%s selected") % types)
    elif ring.selection in labels:
        parts.append(labels[ring.selection])
        if ring.object_types:
            parts.append(translate("Type: %s") % types)
    elif ring.min_count is not None and ring.min_count > 0:
        parts.append(translate("Something selected"))
    low, high = ring.min_count, ring.max_count
    count = ""
    if low is not None and low == high:
        count = "%d" % low
    elif low is not None and high is not None:
        count = "%d\u2013%d" % (low, high)
    elif low is not None and low > 1:
        count = "%d+" % low
    elif high is not None and high > 1:
        count = "\u2264%d" % high
    elif high is not None:
        count = "1"
    if count and parts:
        parts[-1] += " (%s)" % count
    elif count:
        parts.append(count)
    if ring.active_body is not None:
        parts.append(translate("Body active") if ring.active_body else translate("No active body"))
    return ", ".join(parts) or translate("Always")


def type_title(type_id: str) -> str:
    if type_id in TYPE_LABELS:
        return translate(TYPE_LABELS[type_id])
    return type_id.rsplit("::", 1)[-1]


def workbench_title(name: str) -> str:
    handler = Gui.listWorkbenches().get(name)
    return (getattr(handler, "MenuText", "") or name) if handler else name


def own_workbenches() -> list:
    """Installed workbenches that can have rings, sorted by title."""
    names = [n for n in Gui.listWorkbenches() if n not in SKIPPED_WORKBENCHES]
    return sorted(names, key=lambda n: workbench_title(n).casefold())
