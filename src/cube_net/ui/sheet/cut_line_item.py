# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""`CutLineItem`: draws the cut line being created (docs/idea.txt, CUTTING state).

Segments and points follow the usual colouring rules (two-colour dashes, sector circles), with a halo that marks them
as new. Points the user can't edit themselves are drawn as small dots (`net_style.derived_point_radius`) instead: the
counterpart images of the endpoints (docs/idea.txt: z_3, black, on the counterpart cuts) and the points where the line
crosses cube edges (grey; they become vertices of the new cuts). While the line has only its first point, that point's
image is "active" (the line can start there instead: right click -> Start cut from here): under the mouse, it's as big
as a vertex (`set_hovered_image`). Once the line is applied they look like any other
vertex. Off the net (outside it, or in a hole: docs/template_plan.md §8.2) the line cuts nothing: it's thin, dashed
and grey there, and its points are small hollow circles; where it crosses a cut, it enters or leaves the net, and that
point is drawn like an endpoint (with its counterpart image).
While cutting, a thin line goes from the last point to the mouse. While editing, a hollow circle marks the middle of
every segment. A rejected segment flashes black. While a point is being dragged, a part of the line may be off the net;
such a part has no faces to take colours from and is shown without them until the point is released. Optionally,
debug labels name the new points and images.
"""

import contextlib
import math
from collections.abc import Sequence
from itertools import pairwise

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QTransform
from PyQt6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

from cube_net.core.cutting import (
    CutPoint,
    counterpart_image,
    crossings,
    endpoint_point,
    on_the_perimeter,
    pieces,
    segment_crossings,
)
from cube_net.core.geometry import Vec
from cube_net.core.labels import VertexLabel
from cube_net.core.net import HalfEdge, Net
from cube_net.ui import palette
from cube_net.ui.qt_geometry import to_qpointf
from cube_net.ui.sheet import net_style
from cube_net.ui.sheet.net_painting import UP_RIGHT, paint_dashed, paint_labels, paint_vertex


class CutLineItem(QGraphicsItem):
    def __init__(self, net: Net) -> None:
        super().__init__()
        self.setZValue(30)  # above the net, below the bounding rectangle and the ruler
        self._net = net
        self._area = QRectF()
        self._points: tuple[CutPoint, ...] = ()
        self._rubber: tuple[Vec, Vec] | None = None
        self._flash: tuple[tuple[Vec, Vec], ...] | None = None
        self._show_midpoints = False
        self._pressed_midpoint: int | None = None
        self._labels: tuple[tuple[Vec, VertexLabel], ...] = ()

        # The counterpart image under the mouse that the line can start from, drawn bigger (None: none).
        self._hovered_image: Vec | None = None

    # --- state ------------------------------------------------------------------------------------------------------

    def set_area(self, rect: QRectF) -> None:
        """Everything the item can paint on (the sheet plus room for pixel-sized decorations)."""
        self.prepareGeometryChange()
        self._area = QRectF(rect)

    def set_net(self, net: Net) -> None:
        self._net = net
        self.update()

    def set_points(self, points: Sequence[CutPoint]) -> None:
        self._points = tuple(points)
        self.update()

    def set_labels(self, labels: Sequence[tuple[Vec, VertexLabel]]) -> None:
        """Debug labels: (position, label) of new points and images (empty: no labels)."""
        self._labels = tuple(labels)
        self.update()

    def set_hovered_image(self, image: Vec | None) -> None:
        """The image at `image` is under the mouse, and the line can start from it: drawn as big as a vertex."""
        if image != self._hovered_image:
            self._hovered_image = image
            self.update()

    def hovered_image(self) -> Vec | None:
        return self._hovered_image

    def labels(self) -> tuple[tuple[Vec, VertexLabel], ...]:
        return self._labels

    def images(self) -> list[Vec]:
        """Positions of the counterpart images of the points on the perimeter (the line's own, and where it crosses
        cuts)."""
        images = (counterpart_image(self._net, p) for p in self._perimeter_points())
        return [image.position for image in images if image is not None]

    def entries(self) -> list[CutPoint]:
        """Where the segments cross cuts: the line enters or leaves the net there."""
        result: list[CutPoint] = []
        for a, b in pairwise(p.position for p in self._points):
            result += segment_crossings(self._net, a, b) or []
        return result

    def _perimeter_points(self) -> list[CutPoint]:
        return [*(p for p in self._points if p.on_perimeter), *self.entries()]

    def crossings(self) -> list[Vec]:
        """Where the placed segments cross cube edges on the net (between the line's own points)."""
        result: list[Vec] = []
        for a, b in pairwise(p.position for p in self._points):
            result += self._segment_crossings(a, b)
        return result

    def _segment_crossings(self, a: Vec, b: Vec) -> list[Vec]:
        result: list[Vec] = []
        for start, end, on_net in self._parts(a, b):
            if on_net:
                with contextlib.suppress(ValueError):  # it can't be on the net after all (it breaks the rules there)
                    result += crossings(self._net, [start, end])
        return result

    def _parts(self, a: Vec, b: Vec) -> list[tuple[Vec, Vec, bool]]:
        """The segment a-b divided where it crosses cuts, each part on the net or off it."""
        stops = [a, *(c.position for c in segment_crossings(self._net, a, b) or []), b]
        result = []
        for start, end in pairwise(stops):
            m = (start + end) / 2
            result.append((start, end, self._net.contains(m) and on_the_perimeter(self._net, m) is None))
        return result

    def set_rubber_band(self, segment: tuple[Vec, Vec] | None) -> None:
        if segment != self._rubber:
            self._rubber = segment
            self.update()

    def set_flash(self, segments: tuple[tuple[Vec, Vec], ...] | None) -> None:
        self._flash = segments
        self.update()

    def set_pressed_midpoint(self, segment: int | None) -> None:
        """The middle circle of this segment is pressed (the mouse button is down on it): drawn all black."""
        if segment != self._pressed_midpoint:
            self._pressed_midpoint = segment
            self.update()

    def pressed_midpoint(self) -> int | None:
        return self._pressed_midpoint

    def set_show_midpoints(self, show: bool) -> None:
        if show != self._show_midpoints:
            self._show_midpoints = show
            self.update()

    def midpoints(self) -> list[Vec]:
        """The middles of the segments, if they are shown."""
        if not self._show_midpoints:
            return []
        return [(a + b) / 2 for a, b in pairwise(p.position for p in self._points)]

    def points(self) -> tuple[CutPoint, ...]:
        return self._points

    def rubber_band(self) -> tuple[Vec, Vec] | None:
        return self._rubber

    def flash(self) -> tuple[tuple[Vec, Vec], ...] | None:
        return self._flash

    # --- painting ---------------------------------------------------------------------------------------------------

    def boundingRect(self) -> QRectF:
        return QRectF(self._area)

    def paint(
        self, painter: QPainter | None, option: QStyleOptionGraphicsItem | None, widget: QWidget | None = None
    ) -> None:
        if painter is None or not (self._points or self._flash):
            return
        world = painter.worldTransform()
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._rubber is not None:
            self._paint_line(painter, world, self._rubber, palette.RUBBER_BAND, net_style.RUBBER_BAND_PX, dashed=True)
        for a, b in pairwise(p.position for p in self._points):
            self._paint_segment(painter, world, a, b)
        for point in self._points:
            self._paint_point(painter, world, point)
        for entry in self.entries():
            self._paint_point(painter, world, entry)
        for point in self._perimeter_points():
            image = counterpart_image(self._net, point)
            if image is not None:
                hovered = image.position == self._hovered_image
                radius = net_style.VERTEX_RADIUS_PX if hovered else None
                self._paint_dot(painter, world, image.position, palette.COUNTERPART_IMAGE, radius)
        for crossing in self.crossings():
            self._paint_dot(painter, world, crossing, palette.DERIVED_POINT)
        for segment, midpoint in enumerate(self.midpoints()):
            self._paint_midpoint(painter, world, midpoint, pressed=segment == self._pressed_midpoint)
        if self._labels:
            outward = self._outward_directions(world)
            paint_labels(
                painter,
                ((world.map(to_qpointf(p)), outward.get(p, UP_RIGHT), label) for p, label in self._labels),
            )
        for segment in self._flash or ():
            self._paint_line(painter, world, segment, palette.REJECTED, net_style.EDGE_WIDTH_PX)
        painter.restore()

    def _paint_segment(self, painter: QPainter, world: QTransform, a: Vec, b: Vec) -> None:
        halo = net_style.EDGE_WIDTH_PX + 2 * net_style.CUT_LINE_HALO_PX
        for start, end, on_net in self._parts(a, b):
            if not on_net:
                self._paint_line(
                    painter, world, (start, end), palette.CUT_LINE_OFF_NET, net_style.OFF_NET_LINE_PX, dashed=True
                )
                continue
            self._paint_line(painter, world, (start, end), palette.CUT_LINE_HALO, halo)
            try:
                parts = pieces(self._net, start, end)
            except ValueError:  # it can't be on the net after all (the line breaks the rules there)
                self._paint_line(painter, world, (start, end), palette.RUBBER_BAND, net_style.RUBBER_BAND_PX)
                continue
            for piece in parts:
                paint_dashed(painter, world, self._net.body, piece.region, piece.start, piece.end)

    def _outward_directions(self, world: QTransform) -> dict[Vec, QPointF]:
        """For points on the perimeter (endpoints and images): the unit device direction away from the net, so their
        labels don't cover it. The region is on the left of its cut, so "away" is the cut's right side."""
        cuts: dict[Vec, HalfEdge] = {}
        for point in self._points:
            if point.edge is not None:
                cuts[point.position] = point.edge
            image = counterpart_image(self._net, point)
            if image is not None:
                cuts[image.position] = image.edge
        directions = self._away_from_segments(world)
        for position, cut in cuts.items():
            d = to_qpointf(cut.destination.position) - to_qpointf(cut.origin.position)
            outward = QPointF(d.y(), -d.x())
            a, b = world.map(to_qpointf(position)), world.map(to_qpointf(position) + outward)
            device = b - a
            length = math.hypot(device.x(), device.y())
            if length > 0:
                directions[position] = device / length
        return directions

    def _away_from_segments(self, world: QTransform) -> dict[Vec, QPointF]:
        """For points inside the net: the unit device direction opposite to their one or two segments (the bisector
        of the wider angle), so their labels don't lie on the line."""
        directions: dict[Vec, QPointF] = {}
        positions = [p.position for p in self._points]
        for i, p in enumerate(positions):
            neighbours = [positions[j] for j in (i - 1, i + 1) if 0 <= j < len(positions)]
            center = world.map(to_qpointf(p))
            total = QPointF(0, 0)
            for q in neighbours:
                d = world.map(to_qpointf(q)) - center
                length = math.hypot(d.x(), d.y())
                if length > 0:
                    total -= d / length
            length = math.hypot(total.x(), total.y())
            if length > 1e-6:
                directions[p] = total / length
            elif neighbours:  # a straight line through the point: go sideways
                directions[p] = _sideways(center, world.map(to_qpointf(neighbours[0])))
        for a, b in pairwise(positions):  # crossings lie on a straight segment: go sideways too
            for crossing in self._segment_crossings(a, b):
                directions[crossing] = _sideways(world.map(to_qpointf(a)), world.map(to_qpointf(b)))
        return directions

    def _paint_point(self, painter: QPainter, world: QTransform, point: CutPoint) -> None:
        try:
            faces = endpoint_point(self._net, point).faces
        except ValueError:  # off the net: it cuts nothing there
            r = net_style.derived_point_radius()
            painter.setPen(QPen(palette.CUT_LINE_OFF_NET, net_style.OFF_NET_LINE_PX))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(world.map(to_qpointf(point.position)), r, r)
            return
        self._paint_circle(painter, world, point.position, faces)

    @staticmethod
    def _paint_midpoint(painter: QPainter, world: QTransform, p: Vec, pressed: bool = False) -> None:
        """Hollow; all black while pressed (the same size)."""
        r = net_style.midpoint_radius()
        painter.setPen(QPen(palette.PRESSED_MIDPOINT if pressed else palette.VERTEX_OUTLINE, 1))
        painter.setBrush(palette.PRESSED_MIDPOINT if pressed else Qt.BrushStyle.NoBrush)
        painter.drawEllipse(world.map(to_qpointf(p)), r, r)

    @staticmethod
    def _paint_dot(painter: QPainter, world: QTransform, p: Vec, colour: QColor, radius: float | None = None) -> None:
        """A small dot for a point the user can't edit (it follows the line); `radius`: another size than the usual."""
        r = net_style.derived_point_radius() if radius is None else radius
        painter.setPen(QPen(palette.VERTEX_OUTLINE, 1))
        painter.setBrush(colour)
        painter.drawEllipse(world.map(to_qpointf(p)), r, r)

    def _paint_circle(self, painter: QPainter, world: QTransform, p: Vec, faces: frozenset[int]) -> None:
        center = world.map(to_qpointf(p))
        r = net_style.VERTEX_RADIUS_PX
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette.CUT_LINE_HALO)
        halo = r + net_style.CUT_LINE_HALO_PX
        painter.drawEllipse(center, halo, halo)
        paint_vertex(painter, self._net.body, center, faces, r)

    @staticmethod
    def _paint_line(
        painter: QPainter,
        world: QTransform,
        segment: tuple[Vec, Vec],
        colour: QColor,
        width: float,
        dashed: bool = False,
    ) -> None:
        pen = QPen(colour, width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(world.map(to_qpointf(segment[0])), world.map(to_qpointf(segment[1])))


def _sideways(a: QPointF, b: QPointF) -> QPointF:
    """A unit vector perpendicular to a-b (device pixels); up-right if a == b."""
    d = b - a
    length = math.hypot(d.x(), d.y())
    return QPointF(d.y(), -d.x()) / length if length > 0 else UP_RIGHT
