# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""`GuideItem`: draws the guiding line (core/guide.py).

- Once it's made: a thin black line straight across the whole sheet, and black dots where it crosses the net's cuts
  and fold lines (not at the net's vertices, which look as they always do). The dot under the mouse is as big as a
  vertex (`set_hovered_dot`): the cut line snaps to it.
- While it's being made (GUIDING): its first point, and a thin black segment from it to where a click would put the
  second one (`set_rubber_band`). The first point on a cut or a fold line is a black dot; at a vertex of the net,
  nothing (the vertex shows as it always does); elsewhere (outside the net, in a hole, inside a face), a small hollow
  circle, as a cut line's point off the net.
"""

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPainter, QPen, QTransform
from PyQt6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

from cube_net.core.cutting import on_the_perimeter
from cube_net.core.geometry import Box, Vec, on_segment
from cube_net.core.guide import Guide, GuideDot, guide_dots
from cube_net.core.net import Net
from cube_net.ui import palette
from cube_net.ui.qt_geometry import to_qpointf
from cube_net.ui.sheet import net_style


class GuideItem(QGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self.setZValue(25)  # above the net, below the cut line
        self._area = QRectF()
        self._net: Net | None = None
        self._guide: Guide | None = None
        self._start: Vec | None = None
        self._across: tuple[Vec, Vec] | None = None
        self._dots: tuple[GuideDot, ...] = ()
        self._rubber: tuple[Vec, Vec] | None = None
        self._hovered: Vec | None = None

    # --- state ------------------------------------------------------------------------------------------------------

    def set_area(self, rect: QRectF) -> None:
        """Everything the item can paint on (the sheet plus room for pixel-sized decorations)."""
        self.prepareGeometryChange()
        self._area = QRectF(rect)

    def set_state(self, net: Net, guide: Guide | None, start: Vec | None, sheet: Box) -> None:
        """Show `guide` (None: none) over `sheet`, with its dots on `net`, and `start`, the first point of the one being
        made (None: none is)."""
        if (net, guide, start) == (self._net, self._guide, self._start):
            return
        if net is not self._net or guide != self._guide:
            self._dots = () if guide is None else guide_dots(net, guide)
            self._across = None if guide is None else guide.across(sheet)
        self._net, self._guide, self._start = net, guide, start
        if start is None:
            self._rubber = None
        self.update()

    def dots(self) -> tuple[GuideDot, ...]:
        return self._dots

    def guide(self) -> Guide | None:
        return self._guide

    def across(self) -> tuple[Vec, Vec] | None:
        """The guiding line's part on the sheet (None: there's none)."""
        return self._across

    def set_rubber_band(self, segment: tuple[Vec, Vec] | None) -> None:
        """GUIDING: the segment from the first point to where the second one would go (None: none)."""
        if segment != self._rubber:
            self._rubber = segment
            self.update()

    def rubber_band(self) -> tuple[Vec, Vec] | None:
        return self._rubber

    def set_hovered_dot(self, dot: Vec | None) -> None:
        """The dot at `dot` is under the mouse: drawn as big as a vertex."""
        if dot != self._hovered:
            self._hovered = dot
            self.update()

    def hovered_dot(self) -> Vec | None:
        return self._hovered

    # --- painting ---------------------------------------------------------------------------------------------------

    def boundingRect(self) -> QRectF:
        return QRectF(self._area)

    def paint(
        self, painter: QPainter | None, option: QStyleOptionGraphicsItem | None, widget: QWidget | None = None
    ) -> None:
        if painter is None or (self._across is None and self._start is None):
            return
        world = painter.worldTransform()
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for segment in (self._across, self._rubber):
            if segment is not None:
                painter.setPen(QPen(palette.GUIDE_LINE, net_style.GUIDE_LINE_PX))
                painter.drawLine(world.map(to_qpointf(segment[0])), world.map(to_qpointf(segment[1])))
        for dot in self._dots:
            hovered = dot.position == self._hovered
            self._paint_dot(painter, world, dot.position, net_style.VERTEX_RADIUS_PX if hovered else None)
        if self._start is not None:
            self._paint_start(painter, world, self._start)
        painter.restore()

    def _paint_start(self, painter: QPainter, world: QTransform, start: Vec) -> None:
        net = self._net
        if net is None or any(v.position == start for v in net.vertices):
            return  # a vertex: it shows as it always does
        on_fold = any(on_segment(start, f.origin.position, f.destination.position) for f in net.fold_edges())
        if on_fold or on_the_perimeter(net, start) is not None:
            self._paint_dot(painter, world, start)
            return
        r = net_style.derived_point_radius()
        painter.setPen(QPen(palette.CUT_LINE_OFF_NET, net_style.OFF_NET_LINE_PX))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(world.map(to_qpointf(start)), r, r)

    @staticmethod
    def _paint_dot(painter: QPainter, world: QTransform, p: Vec, radius: float | None = None) -> None:
        r = net_style.derived_point_radius() if radius is None else radius
        painter.setPen(QPen(palette.VERTEX_OUTLINE, 1))
        painter.setBrush(palette.GUIDE_DOT)
        painter.drawEllipse(world.map(to_qpointf(p)), r, r)
