# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""`Editor`: the state machine of the main feature (docs/idea.txt; docs/plan.md, section 5.1). No Qt.

DEFAULT       click on a cut or a vertex    -> the cut line starts there              -> CUTTING
              start off the net (outside it, in a hole: right click -> Start cut from here, or Place a vertex)
                                            -> the cut line starts there              -> CUTTING
CUTTING       only the first point placed: it moves to its image on the counterpart of its cut (and back)
              click anywhere                -> a new point (if the segment is valid), on the fold line if clicked on it;
                                               off the net too (outside it, in a hole): it cuts nothing there
              the line divides the net      -> it ends where it leaves the net (the rest dropped) -> CUT_EDITING
                                               (docs/template_plan.md §8.2: a line from the outside into a hole only
                                               opens a ring, and goes on)
CUT_EDITING   click a segment's middle      -> a new point there
              delete an inner point         -> (if the shortcut segment is valid)
              move a point                  -> (if its segments stay valid; endpoints walk along the perimeter;
                                                 inner points snap to fold lines and may not go near the perimeter)
              click a cut                   -> the half with its counterpart moves onto it -> CUT_APPROVING
                                               (rejected if the counterpart is in the same half)
CUT_APPROVING approve (if the halves don't overlap) -> they are glued for good: the new net -> DEFAULT
DEFAULT       right click -> Guiding line   -> its first point                        -> GUIDING
GUIDING       click, Place a vertex, Set slope -> the guiding line is made (core/guide.py) -> DEFAULT
              (a rearrangement makes it go away; the cut line snaps to it and to its dots)
any state     move the origin               -> the coordinates shown and typed are shifted (`Origin`)

Every one of these changes is an action that can be undone and redone (see `History`).

The UI decides where a click lands: on a perimeter vertex (inside its circle), on a cut (inside its hitbox), on a fold
line (inside its hitbox), or elsewhere; in that order of priority. A rejected click
returns a `Rejection` with the segments to flash black.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from cube_net.core.cutting import (
    MAX_POINTS_AFTER_FIRST,
    CounterpartImage,
    CutLine,
    CutPoint,
    LineProblem,
    RealCut,
    Rearranged,
    SplitNet,
    TooLong,
    TooLongKind,
    added_segment_problem,
    along,
    approve,
    closest_straight_point,
    counterpart_image,
    invalid_segments,
    line_meets_segment,
    line_too_long,
    net_too_long,
    point_too_long,
    project_onto,
    real_cut,
    rearrange,
    segment_problem,
    split_net,
    start_problem,
    straighten,
)
from cube_net.core.geometry import Box, Vec
from cube_net.core.guide import Guide, GuideDot
from cube_net.core.history import ActionKind, History
from cube_net.core.net import HalfEdge, Net, NetVertex, boundary_edge_from
from cube_net.core.origin import DEFAULT_ORIGIN, Origin
from cube_net.core.sheet import sheet_box


class EditorState(Enum):
    DEFAULT = "default"
    CUTTING = "cutting"
    CUT_EDITING = "cut_editing"
    CUT_APPROVING = "cut_approving"

    # The guiding line's first point is placed: the next click (or Place a vertex, or Set slope) finishes it.
    GUIDING = "guiding"


@dataclass(frozen=True, slots=True)
class EditorSnapshot:
    """The editor's whole state at some moment. Nets and rearrangements are never changed once they're made, so holding
    on to them is enough."""

    net: Net
    points: tuple[CutPoint, ...] | None
    rearranged: Rearranged | None
    approved_cuts: int

    # The origin of the coordinates shown and typed.
    origin: Origin = DEFAULT_ORIGIN

    # The guiding line's first point, while it's being made (GUIDING).
    guide_start: Vec | None = None

    # The guiding line, once it's made (until a rearrangement).
    guide: Guide | None = None


@dataclass(frozen=True, slots=True)
class Rejection:
    # The segments that break the rules (to be shown in black for a moment).
    segments: tuple[tuple[Vec, Vec], ...]

    # The line to show meanwhile, if it differs from the current one (deleting a point: without that point).
    preview: tuple[CutPoint, ...] | None = None

    # The point that made it refused because its numbers would be too long (None: refused by the rules).
    too_long: TooLong | None = None

    # The rule of the line it breaks (None: too long, too many points, or a cut that can't be glued).
    problem: LineProblem | None = None

    @property
    def segment(self) -> tuple[Vec, Vec]:
        return self.segments[0]


class Editor:
    def __init__(self, net: Net) -> None:
        self.net = net
        self.cut_line: CutLine | None = None
        self.rearranged: Rearranged | None = None
        self._split: tuple[tuple[CutPoint, ...], SplitNet] | None = None
        self._real_cache: tuple[Net, tuple[CutPoint, ...], RealCut | None] | None = None

        # How many cuts have been approved so far (0: this is still the net the editor started with).
        self.approved_cuts = 0

        # The origin of the coordinates shown and typed.
        self.origin = Origin()

        # The guiding line's first point while it's being made, and the guiding line once it's made (core/guide.py).
        self.guide_start: Vec | None = None
        self.guide: Guide | None = None

        self.history: History[EditorSnapshot] = History()

    @property
    def state(self) -> EditorState:
        if self.rearranged is not None:
            return EditorState.CUT_APPROVING
        if self.cut_line is None:
            return EditorState.DEFAULT if self.guide_start is None else EditorState.GUIDING
        return EditorState.CUT_EDITING if self._closed(tuple(self.cut_line.points)) else EditorState.CUTTING

    def real_cut(self) -> RealCut | None:
        """What the cut line cuts (its parts on the net), if there's a line (docs/template_plan.md §8.2)."""
        if self.cut_line is None:
            return None
        return self._real(tuple(self.cut_line.points))

    def _real(self, points: tuple[CutPoint, ...]) -> RealCut | None:
        if self._real_cache is None or self._real_cache[0] is not self.net or self._real_cache[1] != points:
            self._real_cache = (self.net, points, real_cut(self.net, points))
        return self._real_cache[2]

    def _closed(self, points: tuple[CutPoint, ...]) -> bool:
        """Does the line divide the net in two, exactly at its last point (it's finished)?"""
        if len(points) < 2 or not points[-1].on_perimeter:
            return False
        real = self._real(points)
        return real is not None and real.divides_at_end

    def _line_problems(
        self, points: list[CutPoint], changed: Sequence[int], finished: bool
    ) -> tuple[list[int], LineProblem | None]:
        """The segments of `points` that break the rules: of `changed` (and their neighbours, whose entering or leaving
        the net may depend on them), or all of them if the line as a whole doesn't hold (`finished`: it must divide
        the net exactly at its end; otherwise it mustn't divide it before its end); and the rule the first of them
        breaks (none and None: nothing's wrong)."""
        near = sorted({j for i in changed for j in (i - 1, i, i + 1)})
        bad = invalid_segments(self.net, points, near)
        if bad:
            return bad, segment_problem(self.net, points, bad[0])
        real = self._real(tuple(points))
        everything = list(range(len(points) - 1))
        if real is None:
            return everything, LineProblem.ALONG_THE_PERIMETER  # (a segment touching it wrongly: `real_cut`)
        if finished and not real.divides_at_end:
            return [j for j in changed if 0 <= j < len(points) - 1] or everything, LineProblem.NOT_DIVIDED_AT_THE_END
        return [], None

    @property
    def display_net(self) -> Net:
        """The net to show: the rearranged one in CUT_APPROVING, otherwise the current one."""
        return self.rearranged.net if self.rearranged is not None else self.net

    def candidate(
        self,
        p: Vec,
        cut: HalfEdge | None,
        vertex: NetVertex | None = None,
        fold: HalfEdge | None = None,
        straight: bool = False,
        slope: Vec | None = None,
        dot: GuideDot | None = None,
        on_guide: bool = False,
    ) -> CutPoint:
        """The point a click at `p` would create: exactly at `vertex` or `dot` (where the guiding line crosses a cut or
        a fold), on `cut` or `fold` (the closest point of it), on the guiding line (`on_guide`: the mouse is on it), or
        at `p`. `straight` (SHIFT, while cutting): the new segment is horizontal or vertical. `slope` (a locked slope,
        while cutting: a direction, not zero): the new segment goes that way, and wins over `straight`."""
        if slope is not None and self.cut_line is not None:
            return self._sloped_point(self.cut_line.last.position, slope, p, cut, vertex, fold)
        if straight and self.cut_line is not None:
            return self._straight_point(self.cut_line.last.position, p, cut, vertex, fold)
        if dot is not None and vertex is None:
            return self._point_at_dot(dot)
        if cut is not None and vertex is None:
            return self._point_on_cut(project_onto(cut, p), cut)
        if vertex is not None:
            return self._point_at_vertex(vertex)
        if fold is not None:
            return CutPoint(project_onto(fold, p), fold=fold)
        if on_guide and self.guide is not None:
            return CutPoint(self.guide.nearest(p))
        return CutPoint(p)

    def _point_at_dot(self, dot: GuideDot) -> CutPoint:
        """The line's point exactly at `dot`: on its cut, or on its fold line."""
        return self._point_on_cut(dot.position, dot.edge) if dot.on_perimeter else CutPoint(dot.position, fold=dot.edge)

    def _point_at_vertex(self, vertex: NetVertex) -> CutPoint:
        return CutPoint(vertex.position, boundary_edge_from(self.net, vertex), vertex)

    def point_on_cut(self, position: Vec, cut: HalfEdge) -> CutPoint:
        """The line's point at `position`, exactly on `cut`: the vertex, if it's one of the cut's ends."""
        return self._point_on_cut(position, cut)

    def _point_on_cut(self, position: Vec, cut: HalfEdge) -> CutPoint:
        for end in (cut.origin, cut.destination):
            if position == end.position:  # exactly on the end of the cut: that's the vertex
                return self._point_at_vertex(end)
        return CutPoint(position, cut)

    def _straight_point(
        self, anchor: Vec, p: Vec, cut: HalfEdge | None, vertex: NetVertex | None, fold: HalfEdge | None
    ) -> CutPoint:
        """The point near `p` that is straight from `anchor`. What it snaps to must be on its line."""
        p = straighten(anchor, p)
        if vertex is not None and (p - anchor).cross(vertex.position - anchor) == 0:
            return self._point_at_vertex(vertex)
        if cut is not None:
            hit = line_meets_segment(anchor, p, cut.origin.position, cut.destination.position)
            if hit is not None:
                return self._point_on_cut(hit, cut)
        if fold is not None:
            hit = line_meets_segment(anchor, p, fold.origin.position, fold.destination.position)
            if hit is not None:
                return CutPoint(hit, fold=fold)
        return CutPoint(p)

    def _sloped_point(
        self,
        anchor: Vec,
        direction: Vec,
        p: Vec,
        cut: HalfEdge | None,
        vertex: NetVertex | None,
        fold: HalfEdge | None,
    ) -> CutPoint:
        """The point near `p` on the line from `anchor` going `direction` (a locked slope). What the mouse is on gives
        where that line crosses it: a cut, a fold; a perimeter vertex: one of its two cuts, the crossing nearest the
        vertex (the vertex itself only if the line goes through it). Nothing crossed: the line's point nearest `p`."""
        through = anchor + direction
        if vertex is not None:
            hits = [
                (hit, he)
                for he in self.net.boundary_edges()
                if vertex in (he.origin, he.destination)
                and (hit := line_meets_segment(anchor, through, he.origin.position, he.destination.position))
                is not None
                and hit != anchor
            ]
            if hits:
                hit, he = min(hits, key=lambda found: ((found[0] - vertex.position).length_squared(), found[1].id))
                return self._point_on_cut(hit, he)
        for edge, on_perimeter in ((cut, True), (fold, False)):
            if edge is None:
                continue
            hit = line_meets_segment(anchor, through, edge.origin.position, edge.destination.position)
            if hit is not None and hit != anchor:
                return self._point_on_cut(hit, edge) if on_perimeter else CutPoint(hit, fold=edge)
        return CutPoint(along(anchor, direction, p))

    def click(
        self,
        p: Vec,
        cut: HalfEdge | None,
        vertex: NetVertex | None = None,
        fold: HalfEdge | None = None,
        straight: bool = False,
        slope: Vec | None = None,
        dot: GuideDot | None = None,
        on_guide: bool = False,
    ) -> Rejection | None:
        """A left click at sheet point `p`; `vertex`, `cut`, `fold`, `dot` and `on_guide` are what the click hit, if
        anything. `straight`, `slope`: see `candidate`. In GUIDING, see `finish_guide`.

        Returns a `Rejection` if the click would break the rules; None if it was accepted or means nothing here.
        """
        on_perimeter = vertex is not None or cut is not None or (dot is not None and dot.on_perimeter)
        match self.state:
            case EditorState.DEFAULT:
                if on_perimeter:
                    before = self.snapshot()
                    self.cut_line = CutLine([self.candidate(p, cut, vertex, dot=dot)])
                    return self._commit(ActionKind.ADD_POINT, before, made=(0,))
                return None
            case EditorState.CUTTING:
                return self._extend(self.candidate(p, cut, vertex, fold, straight, slope, dot, on_guide))
            case EditorState.GUIDING:
                return self.finish_guide(self.guide_candidate(p, cut, vertex, fold, straight, dot, on_guide))
            case _:
                return None

    # --- the guiding line (core/guide.py) ------------------------------------------------------------------------

    def sheet(self) -> Box:
        """The sheet the net lies on (where the guiding line's points may be)."""
        return sheet_box(v.position for v in self.net.vertices)

    def guide_candidate(
        self,
        p: Vec,
        cut: HalfEdge | None,
        vertex: NetVertex | None = None,
        fold: HalfEdge | None = None,
        straight: bool = False,
        dot: GuideDot | None = None,
        on_guide: bool = False,
    ) -> Vec:
        """GUIDING: the guiding line's second point a click at `p` would make: exactly at `vertex` or `dot`, on `cut`
        or `fold` (the closest point of it), on the guiding line there is (`on_guide`), or at `p`. `straight` (SHIFT):
        straight across or up from the first point."""
        assert self.guide_start is not None
        if straight:
            return straighten(self.guide_start, p)
        if vertex is not None:
            return vertex.position
        if dot is not None:
            return dot.position
        for edge in (cut, fold):
            if edge is not None:
                return project_onto(edge, p)
        if on_guide and self.guide is not None:
            return self.guide.nearest(p)
        return p

    def _guide_problem(self, p: Vec) -> Rejection | None:
        """Why the guiding line can't have a point at `p`: off the sheet, or numbers too long."""
        if not self.sheet().contains(p):
            return Rejection(((p, p),), problem=LineProblem.OFF_THE_SHEET)
        found = point_too_long(TooLongKind.GUIDE, p)
        return None if found is None else Rejection(((p, p),), too_long=found)

    def start_guide(self, p: Vec) -> Rejection | None:
        """DEFAULT: a guiding line starts at `p` (right click -> Guiding line): GUIDING. An action. Refused off the
        sheet, or if its numbers are too long. The guiding line there is stays until the new one is finished."""
        if self.state is not EditorState.DEFAULT:
            raise ValueError(f"a guiding line starts in DEFAULT, not in {self.state.name}")
        rejection = self._guide_problem(p)
        if rejection is not None:
            return rejection
        before = self.snapshot()
        self.guide_start = p
        self._record(ActionKind.START_GUIDE, before)
        return None

    def finish_guide(self, p: Vec) -> Rejection | None:
        """GUIDING: the guiding line goes through its first point and `p` (instead of the one there was): DEFAULT
        again. An action. Refused at the first point, off the sheet, or if its numbers are too long."""
        start = self._guiding()
        if p == start:
            return Rejection(((p, p),), problem=LineProblem.NO_LENGTH)
        rejection = self._guide_problem(p)
        if rejection is not None:
            return rejection
        return self._finish_guide(Guide(start, p - start))

    def finish_guide_with_slope(self, direction: Vec) -> Rejection | None:
        """GUIDING: the guiding line goes through its first point that way (right click -> Set slope): DEFAULT again.
        An action."""
        return self._finish_guide(Guide(self._guiding(), direction))

    def _guiding(self) -> Vec:
        if self.state is not EditorState.GUIDING or self.guide_start is None:
            raise ValueError(f"a guiding line is finished in GUIDING, not in {self.state.name}")
        return self.guide_start

    def _finish_guide(self, guide: Guide) -> Rejection | None:
        before = self.snapshot()
        self.guide_start, self.guide = None, guide
        self._record(ActionKind.FINISH_GUIDE, before)
        return None

    def start_at(self, point: CutPoint) -> Rejection | None:
        """DEFAULT: the line starts at `point`, exactly there (typed coordinates: nothing is rounded): on a cut, or off
        the net (outside it, or in a hole: right click -> Start cut from here). Refused if it's elsewhere
        (`start_problem`) or its numbers are too long."""
        if self.state is not EditorState.DEFAULT:
            raise ValueError(f"a line starts in DEFAULT, not in {self.state.name}: {point}")
        problem = start_problem(self.net, point)
        if problem is not None:
            return Rejection(((point.position, point.position),), problem=problem)
        before = self.snapshot()
        self.cut_line = CutLine([point])
        return self._commit(ActionKind.ADD_POINT, before, made=(0,))

    def start_image(self) -> CounterpartImage | None:
        """CUTTING with only the line's first point placed, on a cut: that point's image on the cut's counterpart (the
        same point of the body), if it's elsewhere. None otherwise (a point at a vertex has no such image)."""
        line = self.cut_line
        if self.state is not EditorState.CUTTING or line is None or len(line.points) != 1:
            return None
        image = counterpart_image(self.net, line.points[0])
        return image if image is not None and image.position != line.points[0].position else None

    def start_from_image(self) -> Rejection | None:
        """The line's first point (its only one) moves to its image (`start_image`): the line starts there instead. An
        action (a move of that point), so it's undone and redone as any other; from there, the image is the point it
        came from. Refused only if its numbers are too long."""
        image = self.start_image()
        if image is None:
            raise ValueError(f"no image to start from (state {self.state.name}, line {self.cut_line})")
        before = self.snapshot()
        self.cut_line = CutLine([CutPoint(image.position, image.edge)])
        return self._commit(ActionKind.MOVE_POINT, before, made=(0,))

    def add_point(self, point: CutPoint) -> Rejection | None:
        """CUTTING: `point`, exactly there, is the line's next point (on the perimeter: its last one). Rejected, as a
        click would be, if the new segment breaks the rules or the line has as many points as it may."""
        if self.state is not EditorState.CUTTING:
            raise ValueError(f"points are added in CUTTING, not in {self.state.name}")
        return self._extend(point)

    def too_many_points(self, point: CutPoint) -> bool:
        """CUTTING: the line already has as many points inside the net as it may, and `point` would be one more."""
        line = self.cut_line
        return line is not None and line.inner_count >= MAX_POINTS_AFTER_FIRST and not point.on_perimeter

    # --- CUT_EDITING ------------------------------------------------------------------------------------------------

    def insert_midpoint(self, i: int) -> Rejection | None:
        """A new point in the middle of segment i (always valid geometrically; limited to 50 points after the first)."""
        line = self._editing_line()
        a, b = line.points[i].position, line.points[i + 1].position
        if line.inner_count >= MAX_POINTS_AFTER_FIRST:
            return Rejection(((a, b),))
        before = self.snapshot()
        points = [*line.points[: i + 1], CutPoint((a + b) / 2), *line.points[i + 1 :]]
        _, problem = self._line_problems(points, (i, i + 1), finished=True)
        if problem is not None:
            return Rejection(((a, b),), problem=problem)  # its middle on the perimeter
        line.points[:] = points
        return self._commit(ActionKind.ADD_POINT, before, made=(i + 1,))

    def delete_point(self, i: int) -> Rejection | None:
        """Delete point i (not the first or the last). Rejected if the segment that replaces its two segments would
        break the rules; the rejection then previews the line without the point, with that segment black."""
        line = self._editing_line()
        if not 0 < i < len(line.points) - 1:
            raise ValueError(f"only inner points can be deleted, not point {i} of {len(line.points)}")
        remaining = [p for j, p in enumerate(line.points) if j != i]
        _, problem = self._line_problems(remaining, (i - 1,), finished=True)
        if problem is not None:
            segment = (remaining[i - 1].position, remaining[i].position)
            return Rejection((segment,), tuple(remaining), problem=problem)
        before = self.snapshot()
        line.points[:] = remaining
        return self._commit(ActionKind.DELETE_POINT, before, made=())

    def drag_target(
        self,
        i: int,
        p: Vec,
        vertex: NetVertex | None = None,
        fold: HalfEdge | None = None,
        current: CutPoint | None = None,
        straight: bool = False,
        slope: Vec | None = None,
        dot: GuideDot | None = None,
        on_guide: bool = False,
    ) -> CutPoint:
        """Where point i goes when dragged to `p`; `current` is where the drag has brought it so far.

        An inner point goes to `p`, or exactly to `dot` (where the guiding line crosses a cut or a fold) if the mouse
        is on it, or onto `fold` if the mouse is in that fold's hitbox, or onto the guiding line (`on_guide`). An
        endpoint goes to the perimeter `vertex` if the mouse is in its circle, or to `dot` if that's on a cut;
        otherwise it walks along the perimeter from `current` towards `p`, passing vertices on the way, and stops where
        it gets no closer. (A first point off the net goes as an inner one.)

        `straight` (SHIFT): the segment from the previous point is horizontal or vertical (the first point has none, so
        it goes as usual). The last point then goes to the point of the perimeter closest to `p` that allows that.
        `slope` (a locked slope: a direction, not zero): the segment from the previous point goes that way, the same
        way; it wins over `straight`.
        """
        line = self._editing_line()
        if slope is not None and i > 0:
            anchor = line.points[i - 1].position
            if line.points[i].edge is None:
                return self._sloped_point(anchor, slope, p, None, None, fold)
            found = closest_straight_point(self.net, anchor, p, slope)
            if found is None:
                return current if current is not None else line.points[i]
            return self._point_on_cut(*found)
        if straight and i > 0:
            anchor = line.points[i - 1].position
            if line.points[i].edge is None:
                return self._straight_point(anchor, p, None, None, fold)
            found = closest_straight_point(self.net, anchor, p)
            if found is None:
                return current if current is not None else line.points[i]
            return self._point_on_cut(*found)
        if line.points[i].edge is None:
            if dot is not None:
                return self._point_at_dot(dot)
            if fold is not None:
                return CutPoint(project_onto(fold, p), fold=fold)
            return CutPoint(self.guide.nearest(p)) if on_guide and self.guide is not None else CutPoint(p)
        if vertex is not None:
            return self._point_at_vertex(vertex)
        if dot is not None and dot.on_perimeter:
            return self._point_at_dot(dot)
        point = current if current is not None else line.points[i]
        while True:
            target = self._closest_on_adjacent_cuts(point, p)
            if target.vertex is None or target.vertex is point.vertex:
                return target
            point = target  # reached the end of the cut: go on along the next one, if that gets closer

    def _closest_on_adjacent_cuts(self, point: CutPoint, p: Vec) -> CutPoint:
        """The point closest to `p` on the point's cut (on either cut, if the point is at a vertex)."""
        assert point.edge is not None
        cuts = [point.edge]
        if point.vertex is not None:
            cuts += [he for he in self.net.boundary_edges() if point.vertex in (he.origin, he.destination)]
        best = min(cuts, key=lambda cut: ((project_onto(cut, p) - p).length_squared(), cut.id))
        projected = project_onto(best, p)
        vertex = next((end for end in (best.origin, best.destination) if end.position == projected), None)
        return CutPoint(projected, best, vertex)

    def move_point(self, i: int, target: CutPoint, over_perimeter: bool = False) -> Rejection | None:
        """Put point i at `target` (from `drag_target`). Rejected, and nothing changes, if its segments break the
        rules; the rejection names those segments at the new position. `over_perimeter`: the mouse is in a hitbox of
        the perimeter, where an inner point may never be released (only the line's ends belong on the perimeter)."""
        line = self._editing_line()
        moved = [*line.points[:i], target, *line.points[i + 1 :]]
        inner_over_perimeter = over_perimeter and not line.points[i].on_perimeter
        problem: LineProblem | None
        if inner_over_perimeter:
            bad, problem = [i - 1, i], LineProblem.ON_THE_PERIMETER
        else:
            bad, problem = self._line_problems(moved, (i - 1, i), finished=True)
        if bad:
            return Rejection(tuple((moved[j].position, moved[j + 1].position) for j in bad), problem=problem)
        if target == line.points[i]:
            return None  # it didn't really move
        before = self.snapshot()
        line.points[:] = moved
        return self._commit(ActionKind.MOVE_POINT, before, made=(i,))

    def split(self) -> SplitNet:
        """The net as it would be with the closed cut line turned into cuts (computed when the line has changed)."""
        line = self._editing_line()
        points = tuple(line.points)
        if self._split is None or self._split[0] != points:
            self._split = (points, split_net(self.net, line))
        return self._split[1]

    def glue(self, clicked: HalfEdge) -> Rejection | None:
        """The user chose the cut `clicked` of `split().net`: rearrange the halves so that it's glued with its
        counterpart. Rejected if the counterpart is in the same half. Cuts of the new line itself mean nothing."""
        split = self.split()
        if clicked in split.line_edges:
            return None
        rearranged = rearrange(split, clicked)
        if rearranged is None:
            return Rejection(((clicked.origin.position, clicked.destination.position),))
        before = self.snapshot()
        self.rearranged = rearranged
        self.guide = None  # the net moves: the guiding line means nothing any more (undone, it's back)
        return self._commit(ActionKind.REARRANGE, before, forget_on_undo=not rearranged.valid)

    def approve(self) -> None:
        """Glue the rearranged halves for good: their net becomes the current one, and it's DEFAULT again."""
        if self.rearranged is None:
            raise RuntimeError(f"nothing to approve in {self.state.name}")
        before = self.snapshot()
        self.net = approve(self.rearranged)
        self.rearranged = None
        self.cut_line = None
        self._split = None
        self.approved_cuts += 1
        self._record(ActionKind.APPROVE, before)

    def move_origin(self, origin: Origin) -> Rejection | None:
        """The coordinates are shown and typed from `origin` from now on (an action, unless it's where it is). Refused
        if its numbers are too long."""
        if origin.position == self.origin.position:
            return None
        found = point_too_long(TooLongKind.ORIGIN, origin.position)
        if found is not None:
            return Rejection(((origin.position, origin.position),), too_long=found)
        before = self.snapshot()
        self.origin = origin
        self._record(ActionKind.MOVE_ORIGIN, before)
        return None

    # --- undo and redo ----------------------------------------------------------------------------------------------

    def undo(self) -> bool:
        """Undo the last action (an approval together with its rearrangement). False if there's nothing to undo."""
        state = self.history.undo()
        if state is None:
            return False
        self._restore(state)
        return True

    def redo(self) -> bool:
        """Redo exactly one undone action. False if there's nothing to redo."""
        state = self.history.redo()
        if state is None:
            return False
        self._restore(state)
        return True

    def snapshot(self) -> EditorSnapshot:
        """The editor's state as it is now."""
        points = tuple(self.cut_line.points) if self.cut_line is not None else None
        return EditorSnapshot(
            self.net, points, self.rearranged, self.approved_cuts, self.origin, self.guide_start, self.guide
        )

    def load(self, state: EditorSnapshot, history: History[EditorSnapshot]) -> None:
        """Continue from a state and a history saved earlier."""
        self._restore(state)
        self.history = history

    def _restore(self, state: EditorSnapshot) -> None:
        self.net = state.net
        self.cut_line = CutLine(list(state.points)) if state.points is not None else None
        self.rearranged = state.rearranged
        self.approved_cuts = state.approved_cuts
        self.origin = state.origin
        self.guide_start, self.guide = state.guide_start, state.guide
        self._split = None

    def _record(self, kind: ActionKind, before: EditorSnapshot, forget_on_undo: bool = False) -> None:
        self.history.record(kind, before, self.snapshot(), forget_on_undo)

    def _commit(
        self,
        kind: ActionKind,
        before: EditorSnapshot,
        made: Sequence[int] = (),
        end: int | None = None,
        forget_on_undo: bool = False,
    ) -> Rejection | None:
        """Keep the action just done (`_record`), unless a point it makes has numbers too long (`MAX_NUMBER_DIGITS`):
        then it's undone and refused, saying which point. `made`: the line's points the action made (`end`: the one
        that's the end the line was cut short to); the points derived from the line, and a rearranged net's vertices,
        are checked anyway."""
        if self.rearranged is not None:
            found = net_too_long(self.rearranged.net)
        elif self.cut_line is not None:
            points = tuple(self.cut_line.points)
            found = line_too_long(self.net, points, self._real(points), made, end)
        else:
            found = None
        if found is not None:
            self._restore(before)
            return Rejection(((found.position, found.position),), too_long=found)
        self._record(kind, before, forget_on_undo)
        return None

    # --- internals --------------------------------------------------------------------------------------------------

    def _editing_line(self) -> CutLine:
        if self.state is not EditorState.CUT_EDITING or self.cut_line is None:
            raise RuntimeError(f"the cut line can only be edited in CUT_EDITING, not in {self.state.name}")
        return self.cut_line

    def _extend(self, point: CutPoint) -> Rejection | None:
        line = self.cut_line
        assert line is not None
        too_many = line.inner_count >= MAX_POINTS_AFTER_FIRST and not point.on_perimeter
        segment = (line.last.position, point.position)
        if too_many:
            return Rejection((segment,))
        problem = added_segment_problem(self.net, line, point)
        if problem is not None:
            return Rejection((segment,), problem=problem)
        points = [*line.points, point]
        real = self._real(tuple(points))
        if real is None:
            return Rejection((segment,), problem=LineProblem.ALONG_THE_PERIMETER)
        cut_short = False
        if real.dividing is not None:  # it divides the net: it ends where it leaves it (beyond is dropped)
            end = real.stops[real.pieces[real.dividing][1]]
            if not end.own:
                points = [*line.points, end.point]
                cut_short = True
                _, problem = self._line_problems(points, (len(points) - 2,), finished=True)
                if problem is not None:
                    return Rejection((segment,), problem=problem)
        before = self.snapshot()
        line.points[:] = points
        last = len(points) - 1
        return self._commit(ActionKind.ADD_POINT, before, made=(last,), end=last if cut_short else None)
