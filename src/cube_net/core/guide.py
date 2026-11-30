# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""The guiding line (right click -> Guiding line, in DEFAULT): a straight line over the whole sheet, through the
point the user started it from, towards a second point or with a slope the user set. It cuts nothing: it's there to
snap the cut line to (its own points, and the dots where it crosses the net's cuts and fold lines).

There's at most one. It's part of the editor's state (`Editor.guide`), so starting and finishing it are actions, and a
rearrangement makes it go away (undone, it's back).
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from cube_net.core.geometry import Box, Vec
from cube_net.core.net import HalfEdge, Net

# How far apart the points of the guiding line are that a point snapped to it can land on, measured as |dx| + |dy|
# along it (as a point projected onto a cut: `PROJECTION_STEP`). The exact closest point would have long numbers.
GUIDE_STEP = Fraction(1, 1000)


@dataclass(frozen=True, slots=True)
class Guide:
    # The point the user started it from.
    point: Vec

    # Which way it goes (not zero; either way along it is the same line).
    direction: Vec

    def __post_init__(self) -> None:
        if self.direction == Vec(0, 0):
            raise ValueError(f"a guiding line needs a direction, not zero (through {self.point})")

    def contains(self, p: Vec) -> bool:
        """Is `p` exactly on the line?"""
        return (p - self.point).cross(self.direction) == 0

    def nearest(self, p: Vec) -> Vec:
        """The point of the line closest to `p`, among points `GUIDE_STEP` apart along it from `point` (so that its
        numbers stay short). It's exactly on the line."""
        d = self.direction
        t = (p - self.point).dot(d) / d.length_squared()
        step = GUIDE_STEP / (abs(d.x) + abs(d.y))
        return self.point + d * (round(t / step) * step)

    def across(self, box: Box) -> tuple[Vec, Vec] | None:
        """The part of the line inside `box` (the sheet), from one side to the other; None if it misses it."""
        d = self.direction
        low, high = None, None  # the range of t (point + t * direction) inside the box
        for p, lo, hi, dp in (
            (self.point.x, box.lo.x, box.hi.x, d.x),
            (self.point.y, box.lo.y, box.hi.y, d.y),
        ):
            if dp == 0:
                if not lo <= p <= hi:
                    return None
                continue
            a, b = (lo - p) / dp, (hi - p) / dp
            a, b = min(a, b), max(a, b)
            low = a if low is None else max(low, a)
            high = b if high is None else min(high, b)
        assert low is not None and high is not None  # the direction isn't zero
        if low > high:
            return None
        return self.point + d * low, self.point + d * high


@dataclass(frozen=True, slots=True)
class GuideDot:
    """Where the guiding line crosses a cut or a fold line (not at a vertex of the net): a point the cut line can snap
    to."""

    position: Vec

    # The cut (the inner half-edge of a perimeter segment) or the fold line it's on.
    edge: HalfEdge

    # Is it on a cut (else on a fold line)?
    on_perimeter: bool


def guide_dots(net: Net, guide: Guide) -> tuple[GuideDot, ...]:
    """Where `guide` crosses the net's cuts (every perimeter cycle) and fold lines, other than at the net's vertices
    (they're shown as they always are). Where it runs along a cut or a fold line, it doesn't cross it: no dots there."""
    vertices = {v.position for v in net.vertices}
    dots: list[GuideDot] = []
    seen: set[Vec] = set()
    edges = [(he, True) for he in net.boundary_edges()] + [(he, False) for he in net.fold_edges()]
    for edge, on_perimeter in edges:
        hit = _crossing(guide, edge.origin.position, edge.destination.position)
        if hit is None or hit in vertices or hit in seen:
            continue
        seen.add(hit)
        dots.append(GuideDot(hit, edge, on_perimeter))
    return tuple(dots)


def _crossing(guide: Guide, a: Vec, b: Vec) -> Vec | None:
    """Where the line crosses segment a-b (its ends included); None if it misses it or runs along it."""
    d, e = guide.direction, b - a
    denominator = d.cross(e)
    if denominator == 0:
        return None
    u = (a - guide.point).cross(d) / denominator  # a + u * e is on the line
    if not 0 <= u <= 1:
        return None
    return a + e * u
