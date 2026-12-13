# SPDX-License-Identifier: MIT
"""Pin an image to a sketch: the image follows the sketch's geometry.

The user draws geometry on features of an image plane (a frame around the
object, a circle on a hole), pins it, and then constrains the sketch as usual.
After every change the image is moved, rotated and scaled (uniformly) so that
it lies under the pinned geometry again, as close as possible over all points
(least squares).

The pin is stored on the image (hidden string property, JSON): the sketch's
name, the image size at pin time and, per pinned vertex, the sketch
geometry's tag, the vertex position and where the vertex lies on the image,
normalised to the image size. Circles and arcs also pin their radius.
No widgets here; components/image_pin.py runs the fit when a sketch changes.
"""

import json
import math

import FreeCAD as App

PIN_PROPERTY = "NyroUI_Pin"
IMAGE_TYPE = "Image::ImagePlane"
SKETCH_TYPE = "Sketcher::SketchObject"
PARALLEL_TOLERANCE = 1e-6  # 1 - |cos| of the angle between the plane normals
START, END, CENTRE = 1, 2, 3  # Sketcher PointPos
MIN_SPREAD = 1e-9  # squared spread below which the pinned points are one point
EPSILON = 1e-9  # changes below this are not written (no needless modified flag)


class Fit:
    """Result of fitting an image to its sketch."""

    def __init__(self, points: int, deviations: list, rotates: bool, scales: bool):
        self.points = points
        self.deviations = deviations  # distance per pinned point after the fit, mm
        self.rotates = rotates  # False: too few distinct points, rotation kept
        self.scales = scales  # False: nothing to take the size from, scale kept

    @property
    def max_deviation(self) -> float:
        return max(self.deviations, default=0.0)


# Finding -------------------------------------------------------------------------------


def is_image(obj) -> bool:
    return obj is not None and obj.TypeId == IMAGE_TYPE


def is_sketch(obj) -> bool:
    return obj is not None and obj.TypeId == SKETCH_TYPE


def _normal(placement) -> App.Vector:
    return placement.Rotation.multVec(App.Vector(0, 0, 1))


def parallel_images(sketch) -> list:
    """Image planes of the sketch's document that lie parallel to the sketch,
    nearest first."""
    normal = _normal(sketch.getGlobalPlacement())
    origin = sketch.getGlobalPlacement().Base
    found = []
    for obj in sketch.Document.Objects:
        if not is_image(obj):
            continue
        placement = obj.getGlobalPlacement()
        if 1.0 - abs(normal.dot(_normal(placement))) > PARALLEL_TOLERANCE:
            continue
        found.append((abs((placement.Base - origin).dot(normal)), obj))
    found.sort(key=lambda item: item[0])
    return [obj for _distance, obj in found]


def pinned_images(sketch) -> list:
    """Image planes pinned to the sketch."""
    return [obj for obj in sketch.Document.Objects
            if is_image(obj) and (read_pin(obj) or {}).get("sketch") == sketch.Name]


def read_pin(image):
    if PIN_PROPERTY not in image.PropertiesList:
        return None
    try:
        pin = json.loads(getattr(image, PIN_PROPERTY))
    except ValueError:
        return None
    return pin if isinstance(pin, dict) else None


# Geometry of image and sketch ----------------------------------------------------------


def _in_sketch(sketch, image) -> App.Placement:
    """The image's placement in the sketch's coordinates."""
    return sketch.getGlobalPlacement().inverse().multiply(image.getGlobalPlacement())


def _flipped(sketch, image) -> bool:
    """True if the image faces the other way than the sketch: its local y axis
    then runs against the sketch's y axis once both x axes agree."""
    return _normal(_in_sketch(sketch, image)).z < 0


def _positions(geometry) -> tuple:
    """Sketcher vertex positions a geometry has: lines no centre (getPoint
    returns the origin for it), circles and ellipses no ends."""
    kind = type(geometry).__name__
    if kind == "Point":
        return (START,)
    if kind in ("Circle", "Ellipse"):
        return (CENTRE,)
    if kind.startswith("ArcOf"):
        return (START, END, CENTRE)
    return (START, END)


def _vertices(sketch):
    """(tag, position, local point) of every vertex of the sketch's geometry."""
    for index, geometry in enumerate(sketch.Geometry):
        tag = getattr(geometry, "Tag", None) or str(index)
        for position in _positions(geometry):
            try:
                point = sketch.getPoint(index, position)
            except (ValueError, IndexError, RuntimeError):
                continue
            yield tag, position, point


def _radii(sketch):
    """(tag, radius) of every circle and arc of the sketch."""
    for index, geometry in enumerate(sketch.Geometry):
        radius = getattr(geometry, "Radius", None)
        if radius:
            yield getattr(geometry, "Tag", None) or str(index), float(radius)


# Pinning -------------------------------------------------------------------------------


def pin(sketch, image) -> int:
    """Pins all current geometry of the sketch to the image; replaces an
    earlier pin. Returns the number of pinned vertices (coincident ones, such
    as a rectangle's corners, each count). Call inside a transaction."""
    size = (float(image.XSize), float(image.YSize))
    to_image = _in_sketch(sketch, image).inverse()
    points = []
    for tag, position, point in _vertices(sketch):
        local = to_image.multVec(point)
        points.append([tag, position, local.x / size[0], local.y / size[1]])
    radii = [[tag, radius / size[0]] for tag, radius in _radii(sketch)]
    data = {"sketch": sketch.Name, "size": size, "points": points, "radii": radii}
    if PIN_PROPERTY not in image.PropertiesList:
        image.addProperty("App::PropertyString", PIN_PROPERTY, "Nyro UI",
                          "Sketch geometry this image follows (Nyro UI)")
        image.setPropertyStatus(PIN_PROPERTY, "Hidden")
    setattr(image, PIN_PROPERTY, json.dumps(data))
    return len(points)


def unpin(image) -> None:
    """Removes the pin; the image stays where it is. Call inside a transaction."""
    if PIN_PROPERTY in image.PropertiesList:
        image.removeProperty(PIN_PROPERTY)


# Fitting -------------------------------------------------------------------------------


def _current_transform(sketch, image, size0):
    """Scale and rotation the image has now, relative to its pinned size."""
    placement = _in_sketch(sketch, image)
    x_axis = placement.Rotation.multVec(App.Vector(1, 0, 0))
    scale = float(image.XSize) / size0[0] if size0[0] else 1.0
    return scale, math.atan2(x_axis.y, x_axis.x), placement.Base.z


def fit(sketch, image, apply: bool = True):
    """Fits the image under the pinned geometry. Returns a Fit, or None if
    the image is not pinned to this sketch or nothing pinned is left."""
    data = read_pin(image)
    if not data or data.get("sketch") != sketch.Name:
        return None
    size0 = data["size"]
    flip = -1.0 if _flipped(sketch, image) else 1.0
    current = {(tag, position): point for tag, position, point in _vertices(sketch)}
    pairs = []  # (q in image units at pin size, p in sketch units)
    for tag, position, u, v in data["points"]:
        point = current.get((tag, position))
        if point is not None:
            pairs.append(((u * size0[0], flip * v * size0[1]), (point.x, point.y)))
    radii_now = dict(_radii(sketch))
    radii = [(rho * size0[0], radii_now[tag]) for tag, rho in data["radii"] if tag in radii_now]
    if not pairs:
        return None

    scale, angle, offset = _current_transform(sketch, image, size0)
    count = len(pairs)
    qx = sum(q[0] for q, _p in pairs) / count
    qy = sum(q[1] for q, _p in pairs) / count
    px = sum(p[0] for _q, p in pairs) / count
    py = sum(p[1] for _q, p in pairs) / count
    centred = [((q[0] - qx, q[1] - qy), (p[0] - px, p[1] - py)) for q, p in pairs]
    spread = sum(q[0] ** 2 + q[1] ** 2 for q, _p in centred)

    rotates = spread > MIN_SPREAD
    if rotates:  # rotation of the least-squares similarity (Umeyama, 2D)
        dot = sum(q[0] * p[0] + q[1] * p[1] for q, p in centred)
        cross = sum(q[0] * p[1] - q[1] * p[0] for q, p in centred)
        angle = math.atan2(cross, dot)
    cos, sin = math.cos(angle), math.sin(angle)
    # With the rotation fixed, the best scale over points and radii.
    numerator = sum(p[0] * (cos * q[0] - sin * q[1]) + p[1] * (sin * q[0] + cos * q[1]) for q, p in centred)
    numerator += sum(rho * radius for rho, radius in radii)
    denominator = spread + sum(rho * rho for rho, _radius in radii)
    scales = denominator > MIN_SPREAD and numerator > 0
    if scales:
        scale = numerator / denominator
    tx = px - scale * (cos * qx - sin * qy)
    ty = py - scale * (sin * qx + cos * qy)

    deviations = []
    for q, p in pairs:
        x = tx + scale * (cos * q[0] - sin * q[1])
        y = ty + scale * (sin * q[0] + cos * q[1])
        deviations.append(math.hypot(p[0] - x, p[1] - y))
    deviations.extend(abs(radius - scale * rho) for rho, radius in radii)

    if apply:
        rotation = App.Rotation(App.Vector(0, 0, 1), math.degrees(angle))
        if flip < 0:
            rotation = rotation.multiply(App.Rotation(App.Vector(1, 0, 0), 180))
        local = App.Placement(App.Vector(tx, ty, offset), rotation)
        _set_image(image, sketch, local, scale * size0[0], scale * size0[1])
    distinct = len({(round(p[0], 6), round(p[1], 6)) for _q, p in pairs})  # a rectangle's corners count once
    return Fit(distinct, deviations, rotates, scales)


def _set_image(image, sketch, local, width: float, height: float) -> None:
    # The image's own Placement: its parent (a Part or group) may be placed too.
    parent_global = image.getGlobalPlacement().multiply(image.Placement.inverse())
    placement = parent_global.inverse().multiply(sketch.getGlobalPlacement()).multiply(local)
    if not _same_placement(image.Placement, placement):
        image.Placement = placement
    if abs(float(image.XSize) - width) > EPSILON:
        image.XSize = width
    if abs(float(image.YSize) - height) > EPSILON:
        image.YSize = height


def _same_placement(a, b) -> bool:
    return (a.Base - b.Base).Length < EPSILON and a.Rotation.isSame(b.Rotation, EPSILON)
