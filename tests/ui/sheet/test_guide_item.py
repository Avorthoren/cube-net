# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

from fractions import Fraction as F

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage, QPainter, QTransform

from cube_net.core.geometry import Box, Vec
from cube_net.core.guide import Guide
from cube_net.core.net import default_net
from cube_net.ui.sheet.guide_item import GuideItem

SCALE = 100.0

# The default cross's sheet.
SHEET = Box(Vec(5, 5), Vec(18, 19))


def render(item: GuideItem) -> tuple[QImage, QTransform]:
    image = QImage(400, 700, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    world = QTransform().scale(SCALE, -SCALE).translate(-9, -15)
    painter = QPainter(image)
    painter.setTransform(world)
    item.paint(painter, None)
    painter.end()
    return image, world


def dark(image: QImage, world: QTransform, p: Vec) -> bool:
    """Is something drawn at `p` (a thin line is antialiased: grey)?"""
    at = world.map(QPointF(float(p.x), float(p.y))).toPoint()
    assert image.rect().contains(at)
    return QColor(image.pixel(at)).lightness() < 230


def item_with(guide: Guide | None = None, start: Vec | None = None) -> GuideItem:
    item = GuideItem()
    item.set_area(QRectF(5, 5, 13, 14))
    item.set_state(default_net(), guide, start, SHEET)
    return item


def test_nothing_drawn_without_a_guide() -> None:
    image, _ = render(item_with())
    assert all(QColor(image.pixel(x, y)) == QColor("white") for x in range(0, 400, 7) for y in range(0, 700, 7))


def test_the_line_across_the_sheet_and_its_dots() -> None:
    item = item_with(Guide(Vec(8, F(25, 2)), Vec(1, 0)))
    assert item.across() == (Vec(5, F(25, 2)), Vec(18, F(25, 2)))
    assert sorted(dot.position.x for dot in item.dots()) == [10, 11, 12, 13]
    image, world = render(item)
    assert dark(image, world, Vec(F(19, 2), F(25, 2)))  # the line, off the net
    assert dark(image, world, Vec(11, F(25, 2)))  # a dot


def test_a_hovered_dot_is_bigger() -> None:
    item = item_with(Guide(Vec(8, F(25, 2)), Vec(1, 0)))
    near = Vec(F(11, 1) + F(4, 100), F(25, 2) + F(4, 100))  # 4 pixels away along both axes
    before, world = render(item)
    item.set_hovered_dot(Vec(11, F(25, 2)))
    after, _ = render(item)
    assert not dark(before, world, near) and dark(after, world, near)


def test_while_it_is_made_the_first_point_and_the_segment_to_the_mouse() -> None:
    item = item_with(start=Vec(9, F(29, 2)))  # off the net: a hollow circle
    item.set_rubber_band((Vec(9, F(29, 2)), Vec(10, F(29, 2))))
    image, world = render(item)
    assert dark(image, world, Vec(F(19, 2), F(29, 2)))  # the segment
    assert not dark(image, world, Vec(F(21, 2), F(29, 2)))  # only to the mouse
    item.set_state(default_net(), None, None, SHEET)
    assert item.rubber_band() is None
