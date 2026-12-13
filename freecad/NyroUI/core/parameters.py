# SPDX-License-Identifier: MIT
"""Named parameters of a document: the variables of every variable set
(App::VarSet), the aliased cells of every spreadsheet and the named
dimensions of every sketch (reference dimensions read only).

Reads and writes them for the parameter card: values are entered as text
("12", "12 mm", "45°"), a leading "=" makes an expression ("=Wall * 2").
Every change is one undo step and recomputes the document. Also finds the
places that use a parameter, from the expressions of all objects.
"""

import re
from dataclasses import dataclass

import FreeCAD as App

from .i18n import QT_TRANSLATE_NOOP, translate

VARSET, SHEET, SKETCH = "App::VarSet", "Spreadsheet::Sheet", "Sketcher::SketchObject"
# Sketch constraints with a value (a dimension)
DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
VARSET_BASE = {"ExpressionEngine", "Label", "Label2", "Visibility"}  # properties every VarSet has

# Types offered when a parameter is added: (property type, label, default value text)
TYPES = (
    ("App::PropertyLength", QT_TRANSLATE_NOOP("NyroUI", "Length"), "10 mm"),
    ("App::PropertyAngle", QT_TRANSLATE_NOOP("NyroUI", "Angle"), "90 °"),
    ("App::PropertyFloat", QT_TRANSLATE_NOOP("NyroUI", "Number"), "1"),
    ("App::PropertyInteger", QT_TRANSLATE_NOOP("NyroUI", "Whole number"), "1"),
    ("App::PropertyBool", QT_TRANSLATE_NOOP("NyroUI", "Yes/No"), "true"),
)
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TRUE_WORDS = ("1", "true", "yes", "on", "ja", "wahr")


@dataclass
class Parameter:
    source: object  # the VarSet, spreadsheet or sketch
    name: str  # property name, cell alias or constraint name
    cell: str = ""  # spreadsheet cell, e.g. "B2"
    constraint: bool = False  # a named dimension of a sketch

    @property
    def key(self) -> tuple:
        return (self.source.Name, self.name)

    @property
    def is_sheet(self) -> bool:
        return bool(self.cell)

    @property
    def path(self) -> str:
        """How a formula names it after the source: "Wall", "Constraints.width"."""
        return "Constraints." + self.name if self.constraint else self.name

    @property
    def editable(self) -> bool:
        """False for a reference dimension: the sketch computes it."""
        return not self.constraint or self._constraint().Driving

    @property
    def removable(self) -> bool:
        return not self.is_sheet and not self.constraint

    def _constraint(self):
        return next(c for c in self.source.Constraints if c.Name == self.name)

    def value(self):
        if self.is_sheet:
            return self.source.get(self.name)
        if self.constraint:
            return self.source.getDatum(self.name)
        return getattr(self.source, self.name)

    def value_text(self) -> str:
        return format_value(self.value())

    def expression(self) -> str:
        """The expression that drives the value (without "="), or ""."""
        if self.is_sheet:
            content = self.source.getContents(self.cell)
            if content.startswith("=") and not _is_constant(content[1:]):
                return content[1:]
            return ""
        engine = dict(self.source.ExpressionEngine)
        if self.constraint:
            return engine.get("." + self.path, engine.get(self.path, ""))
        return engine.get(self.name, "")

    def edit_text(self) -> str:
        """What an editor starts with: "=expression" or the value."""
        expression = self.expression()
        return "=" + expression if expression else self.value_text()

    def type_id(self) -> str:
        return "" if self.is_sheet or self.constraint else self.source.getTypeIdOfProperty(self.name)

    def description(self) -> str:
        if self.constraint:
            return translate("Reference dimension, computed by the sketch") if not self.editable else ""
        return "" if self.is_sheet else self.source.getDocumentationOfProperty(self.name)


def format_value(value) -> str:
    if hasattr(value, "UserString"):
        return value.UserString
    if isinstance(value, bool):
        return translate("Yes") if value else translate("No")
    if isinstance(value, float):
        return ("%.6g" % value)
    return str(value)


def _is_constant(text: str) -> bool:
    try:
        App.Units.Quantity(text)
        return True
    except Exception:
        return False


# Reading -----------------------------------------------------------------------------

def sources(doc) -> list:
    """[(source object, [Parameter])] of a document: variable sets first, then
    spreadsheets, then sketches, each in document order; sources without
    parameters are left out except variable sets (an empty one is where new
    parameters go)."""
    if doc is None:
        return []
    result = []
    for obj in doc.Objects:
        if obj.isDerivedFrom(VARSET):
            result.append((obj, _varset_parameters(obj)))
    for kind, read in ((SHEET, _sheet_parameters), (SKETCH, _sketch_parameters)):
        for obj in doc.Objects:
            if obj.isDerivedFrom(kind):
                found = read(obj)
                if found:
                    result.append((obj, found))
    return result


def _varset_parameters(varset) -> list:
    found = []
    for name in varset.PropertiesList:
        if name in VARSET_BASE:
            continue
        status = varset.getPropertyStatus(name)
        if "Hidden" in status:
            continue
        found.append(Parameter(varset, name))
    return sorted(found, key=lambda p: p.name.lower())


def _sheet_parameters(sheet) -> list:
    found = []
    for cell in sheet.getUsedCells():
        alias = sheet.getAlias(cell)
        if alias:
            found.append(Parameter(sheet, alias, cell))
    return found


def _sketch_parameters(sketch) -> list:
    """The named dimensions, in constraint order."""
    return [Parameter(sketch, c.Name, constraint=True) for c in sketch.Constraints
            if c.Name and c.Type in DIMENSIONS]


def count(doc) -> int:
    return sum(len(params) for _source, params in sources(doc))


# Writing -----------------------------------------------------------------------------

def set_text(param: Parameter, text: str) -> None:
    """Sets a parameter from what the user typed, as one undo step, and recomputes.
    Raises ValueError with a message for the user if the text does not fit."""
    text = text.strip()
    if not text:
        raise ValueError(translate("Enter a value"))
    if not param.editable:
        raise ValueError(translate("A reference dimension is computed by the sketch"))
    doc = param.source.Document
    doc.openTransaction(translate("Change parameter %s") % param.name)
    try:
        if param.is_sheet:
            param.source.set(param.cell, text)
        elif param.constraint:
            _set_dimension(param, text)
        elif text.startswith("="):
            param.source.setExpression(param.name, text[1:].strip())
        else:
            param.source.setExpression(param.name, None)
            setattr(param.source, param.name, _converted(param, text))
    except ValueError:
        doc.abortTransaction()
        raise
    except Exception as exc:
        doc.abortTransaction()
        if text.startswith("="):
            raise ValueError(translate("Expression not valid: %s") % _first_line(exc)) from exc
        raise ValueError(translate("“%s” is not a valid value, e.g. 12 mm") % text) from exc
    doc.commitTransaction()
    doc.recompute()
    if param.constraint and "Invalid" in param.source.State:
        doc.undo()  # the sketch cannot be solved with it: keep the old value
        doc.recompute()
        raise ValueError(translate("The sketch cannot be solved with %s") % text)


def _set_dimension(param: Parameter, text: str) -> None:
    sketch = param.source
    if text.startswith("="):
        sketch.setExpression(param.path, text[1:].strip())
        return
    sketch.setExpression(param.path, None)
    quantity = App.Units.Quantity(text.replace(",", "."))
    if quantity.Unit == App.Units.Unit():  # a bare number: in the unit of the dimension
        quantity = App.Units.Quantity(quantity.Value, param.value().Unit)
    try:
        sketch.setDatum(param.name, quantity)
    except Exception as exc:  # e.g. a negative radius
        raise ValueError(translate("The sketch does not accept %s") % text) from exc


def _converted(param: Parameter, text: str):
    current = param.value()
    if isinstance(current, bool):
        return text.lower() in TRUE_WORDS
    if isinstance(current, int):
        try:
            return int(text)
        except ValueError:
            raise ValueError(translate("Enter a whole number")) from None
    if isinstance(current, float):
        try:
            return float(text.replace(",", "."))
        except ValueError:
            raise ValueError(translate("Enter a number")) from None
    if hasattr(current, "UserString"):
        return text  # the property parses units itself
    return text


def step(param: Parameter, direction: int, large: bool) -> None:
    """Changes a numeric value by one unit (or ten) in the unit it is shown in."""
    value = param.value()
    amount = (10 if large else 1) * direction
    if isinstance(value, bool) or param.expression():
        return
    if isinstance(value, (int, float)):
        set_text(param, format_value(value + amount))
        return
    if hasattr(value, "getUserPreferred"):
        _text, factor, unit = value.getUserPreferred()
        shown = value.Value / factor + amount
        set_text(param, "%s %s" % (repr(round(shown, 9)), unit))


def add(doc, name: str, type_id: str, text: str) -> Parameter:
    """Adds a variable to the document's first variable set (created if there
    is none), as one undo step."""
    name = name.strip()
    if not NAME.match(name):
        raise ValueError(translate("Use letters, digits and _ only, starting with a letter"))
    doc.openTransaction(translate("Add parameter %s") % name)
    try:
        varset = next((o for o in doc.Objects if o.isDerivedFrom(VARSET)), None)
        if varset is None:
            varset = doc.addObject(VARSET, "Parameters")
            varset.Label = translate("Parameters")
        if name in varset.PropertiesList:
            raise ValueError(translate("There is already a parameter %s") % name)
        varset.addProperty(type_id, name, "Base")
        param = Parameter(varset, name)
        try:
            setattr(varset, name, _converted(param, text))
        except Exception:
            varset.removeProperty(name)
            raise
    except ValueError:
        doc.abortTransaction()
        raise
    except Exception as exc:
        doc.abortTransaction()
        raise ValueError(_first_line(exc)) from exc
    doc.commitTransaction()
    doc.recompute()
    return param


def remove(param: Parameter) -> None:
    if not param.removable:
        return
    doc = param.source.Document
    doc.openTransaction(translate("Remove parameter %s") % param.name)
    param.source.removeProperty(param.name)
    doc.commitTransaction()
    doc.recompute()


def _first_line(exc: Exception) -> str:
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


# Users -----------------------------------------------------------------------------------

def users(param: Parameter) -> list:
    """["Pad.Length", ...]: the properties whose expression uses the parameter."""
    source = param.source
    names = {re.escape(source.Name), re.escape("<<%s>>" % source.Label)}
    if NAME.match(source.Label):
        names.add(re.escape(source.Label))
    qualified = r"(?:%s)\.%s\b" % ("|".join(sorted(names)), re.escape(param.path))
    pattern = re.compile(r"(?<![\w.])" + qualified)
    # Inside the same object: "Wall", or ".Constraints.width" in a sketch.
    local = re.compile((r"(?<![\w])\.?" if param.constraint else r"(?<![\w.<>])") + r"%s\b" % re.escape(param.path))
    found = []
    for obj in source.Document.Objects:
        for path, expression in getattr(obj, "ExpressionEngine", ()):
            if obj is source and path.lstrip(".") == param.path:
                continue
            if pattern.search(expression) or (obj is source and local.search(expression)):
                found.append("%s.%s" % (obj.Label, path))
    return found
