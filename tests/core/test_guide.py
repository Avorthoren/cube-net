# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

from fractions import Fraction as F

import pytest

from cube_net.core.geometry import Box, Vec
from cube_net.core.guide import GUIDE_STEP, Guide, guide_dots
from cube_net.core.net import Net, default_net


@pytest.fixture
def net() -> Net:
    return default_net()


def v(x: str, y: str) -> Vec:
    return Vec(F(x), F(y))


def test_a_direction_is_needed() -> None:
    with pytest.raises(ValueError):
        Guide(Vec(1, 1), Vec(0, 0))


def test_nearest_is_on_the_line_with_short_numbers() -> None:
    guide = Guide(Vec(0, 0), Vec(1, 3))
    p = guide.nearest(v("1.2345", "0.777"))
    assert guide.contains(p)
    exact = (v("1.2345", "0.777").dot(Vec(1, 3)) / 10) * 1  # the exact closest point's t
    assert abs(p.x - exact) <= GUIDE_STEP  # within a step of it
    assert p.x.denominator <= 4000 and p.y.denominator <= 4000


def test_across_the_sheet() -> None:
    box = Box(Vec(0, 0), Vec(10, 10))
    assert Guide(Vec(2, 3), Vec(1, 0)).across(box) == (Vec(0, 3), Vec(10, 3))
    assert Guide(Vec(5, 5), Vec(1, 1)).across(box) == (Vec(0, 0), Vec(10, 10))
    assert Guide(Vec(5, 5), Vec(2, -1)).across(box) == (Vec(0, F(15, 2)), Vec(10, F(5, 2)))
    assert Guide(Vec(20, 20), Vec(1, 0)).across(box) is None
    assert Guide(Vec(20, 20), Vec(1, 1)).across(box) == (Vec(0, 0), Vec(10, 10))  # the same line


def test_dots_on_cuts_and_fold_lines(net: Net) -> None:
    """y = 12.5 crosses the cross's arm: its left and right cuts (x = 10, 13), and the fold lines x = 11, x = 12."""
    dots = {dot.position: dot.on_perimeter for dot in guide_dots(net, Guide(v("8", "12.5"), Vec(1, 0)))}
    assert dots == {v("10", "12.5"): True, v("11", "12.5"): False, v("12", "12.5"): False, v("13", "12.5"): True}


def test_no_dots_at_vertices_nor_along_edges(net: Net) -> None:
    assert guide_dots(net, Guide(Vec(11, 14), Vec(1, -1))) == ()  # through A_1, D_1, F_2 only
    along = {dot.position for dot in guide_dots(net, Guide(Vec(11, 0), Vec(0, 1)))}
    assert along == set()  # x = 11 runs along cuts and fold lines, and meets the rest at vertices


def test_a_dot_knows_its_edge(net: Net) -> None:
    dot = next(d for d in guide_dots(net, Guide(v("8", "12.5"), Vec(1, 0))) if d.position == v("10", "12.5"))
    a, b = dot.edge.origin.position, dot.edge.destination.position
    assert {a.x, b.x} == {10} and dot.edge.region is not None
