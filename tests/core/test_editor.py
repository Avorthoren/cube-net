# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

from collections.abc import Callable
from fractions import Fraction as F
from random import Random

import pytest

from cube_net.core.body import CUBE
from cube_net.core.cutting import MAX_POINTS_AFTER_FIRST, CutLine, CutPoint, LineProblem, TooLongKind
from cube_net.core.editor import Editor, EditorState
from cube_net.core.geometry import MAX_NUMBER_DIGITS, Axis, LongNumber, Part, Vec, digits, quantize
from cube_net.core.guide import Guide
from cube_net.core.labels import PointLabels, vertex_labels
from cube_net.core.net import HalfEdge, Net, NetVertex, boundary_vertex_at, default_net, validate_net


@pytest.fixture
def net() -> Net:
    return default_net()


@pytest.fixture
def cut(net: Net) -> Callable[[str], HalfEdge]:
    labels = vertex_labels(net, PointLabels(CUBE))
    by_name = {f"{labels[he.origin]}-{labels[he.destination]}": he for he in net.boundary_edges()}
    return lambda name: by_name[name]


def v(x: str, y: str) -> Vec:
    return Vec(F(x), F(y))


def positions(editor: Editor) -> list[Vec]:
    assert editor.cut_line is not None
    return [p.position for p in editor.cut_line.points]


def test_corner_cut_from_idea(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    """docs/idea.txt: x on A_1-B_1, y inside face 1, z on B_1-D_1."""
    editor = Editor(net)
    assert editor.state is EditorState.DEFAULT
    assert editor.click(v("11.5", "13.99"), cut("B_1-A_1")) is None  # projected onto the cut
    assert editor.state is EditorState.CUTTING
    assert editor.click(v("11.5", "13.5"), None) is None
    assert editor.click(v("11.99", "13.5"), cut("D_1-B_1")) is None
    assert editor.state is EditorState.CUT_EDITING
    assert positions(editor) == [v("11.5", "14"), v("11.5", "13.5"), v("12", "13.5")]


def test_click_off_any_cut_in_default_does_nothing(net: Net) -> None:
    editor = Editor(net)
    assert editor.click(v("11.5", "12.5"), None) is None
    assert editor.state is EditorState.DEFAULT and editor.cut_line is None


def test_rejection_keeps_the_line_and_reports_the_segment(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    rejection = editor.click(v("12.5", "12"), None)  # through the perimeter's vertex D_1 at (12, 13)
    assert rejection is not None
    assert rejection.segment == (v("11.5", "14"), v("12.5", "12"))
    assert positions(editor) == [v("11.5", "14")]


def test_points_outside_the_net_and_the_line_ends_where_it_divides_it(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    """From the top of face 1 down, out of it into the empty corner on the left: the line divides the net where it
    leaves it, and ends there (the point clicked outside is dropped)."""
    editor = Editor(net)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    assert editor.click(v("10.5", "13.5"), None) is None  # outside the net
    assert editor.state is EditorState.CUT_EDITING
    assert positions(editor) == [v("11.5", "14"), v("11", "13.75")]  # where it left face 1


def test_two_images_of_the_same_point_may_be_the_ends(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    """From A_1 down through faces 1, 2, 6, 5 to A_3 (allowed, even though nothing can be glued afterwards)."""
    editor = Editor(net)
    editor.click(v("11", "14"), cut("B_1-A_1"))
    for y in ("13.5", "12.5", "11.5", "10.5"):
        assert editor.click(v("11.5", y), None) is None
    assert editor.click(v("11", "10"), cut("A_3-B_3")) is None
    assert editor.state is EditorState.CUT_EDITING


def test_at_most_50_points_after_the_first(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    editor.click(v("10", "12.01"), cut("A_2-E_2"))
    for i in range(MAX_POINTS_AFTER_FIRST):  # a zigzag inside face 4
        x = F(1001, 100) + F(i, 100) * F(97, 100)
        y = F(1202, 100) if i % 2 else F(1298, 100)
        assert editor.click(Vec(x, y), None) is None, i
    assert editor.click(v("10.9", "12.5"), None) is not None  # a 51st point after the first
    assert editor.click(v("10.9", "13"), cut("C_1-A_2")) is None  # but it may still end
    assert editor.state is EditorState.CUT_EDITING


def test_clicks_after_the_line_is_closed_are_ignored_for_now(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    editor.click(v("11.5", "13.5"), None)
    editor.click(v("12", "13.5"), cut("D_1-B_1"))
    assert editor.click(v("11.7", "13.7"), None) is None
    assert len(positions(editor)) == 3


def test_candidate(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    assert editor.candidate(v("11.5", "13.9"), cut("B_1-A_1")).position == v("11.5", "14")
    assert editor.candidate(v("11.5", "13.9"), None).position == v("11.5", "13.9")


def vertex_at(net: Net, x: int, y: int) -> NetVertex:
    found = boundary_vertex_at(net, Vec(x, y), F(1, 100))
    assert found is not None
    return found


def test_start_and_end_at_perimeter_vertices(net: Net) -> None:
    """From the reflex corner C_1 across face 2 to G_1 (docs/idea.txt: cuts may start / end at vertices)."""
    editor = Editor(net)
    c1, g1 = vertex_at(net, 11, 13), vertex_at(net, 12, 12)
    assert editor.click(v("11.02", "12.98"), None, c1) is None  # anywhere in the circle: exactly the vertex
    assert editor.cut_line is not None and editor.cut_line.points[0].vertex is c1
    assert editor.click(v("11.5", "12.5"), None) is None
    assert editor.click(v("11.99", "12.01"), None, g1) is None
    assert editor.state is EditorState.CUT_EDITING
    assert positions(editor) == [Vec(11, 13), v("11.5", "12.5"), Vec(12, 12)]


def test_vertex_wins_over_the_cut(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    editor.click(v("11.02", "13.98"), cut("B_1-A_1"), vertex_at(net, 11, 14))
    assert positions(editor) == [Vec(11, 14)]


def test_vertex_segment_must_go_into_the_net(net: Net) -> None:
    editor = Editor(net)
    editor.click(v("11", "13"), None, vertex_at(net, 11, 13))  # C_1: the empty quadrant is up-left
    assert editor.click(v("10.5", "13.5"), None) is not None  # outside the net
    assert editor.click(v("10.5", "12.5"), None) is None  # into face 4


def test_ending_at_the_starting_vertex_is_rejected(net: Net) -> None:
    editor = Editor(net)
    c1 = vertex_at(net, 11, 13)
    editor.click(v("11", "13"), None, c1)
    editor.click(v("11.5", "12.5"), None)
    assert editor.click(v("11", "13"), None, c1) is not None


def test_projection_onto_the_end_of_a_cut_is_that_vertex(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    editor.click(v("10.8", "13.99"), cut("B_1-A_1"))  # beyond A_1: projected onto the end of the cut
    assert editor.cut_line is not None
    start = editor.cut_line.points[0]
    assert start.position == Vec(11, 14)
    assert start.vertex is not None and start.vertex.position == Vec(11, 14)


@pytest.fixture
def editing(net: Net, cut: Callable[[str], HalfEdge]) -> Editor:
    """The corner cut of docs/idea.txt, closed: x (11.5, 14), y (11.5, 13.5), z (12, 13.5)."""
    editor = Editor(net)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    editor.click(v("11.5", "13.5"), None)
    editor.click(v("12", "13.5"), cut("D_1-B_1"))
    return editor


def test_insert_midpoint(editing: Editor) -> None:
    assert editing.insert_midpoint(0) is None
    assert positions(editing) == [v("11.5", "14"), v("11.5", "13.75"), v("11.5", "13.5"), v("12", "13.5")]
    assert editing.state is EditorState.CUT_EDITING


def test_insert_midpoint_respects_the_limit(editing: Editor) -> None:
    for _ in range(MAX_POINTS_AFTER_FIRST - 2):
        assert editing.insert_midpoint(0) is None
    assert editing.insert_midpoint(0) is not None
    assert len(positions(editing)) == MAX_POINTS_AFTER_FIRST + 1


def test_delete_inner_point(editing: Editor) -> None:
    assert editing.delete_point(1) is None  # x-z is a valid shortcut inside face 1
    assert positions(editing) == [v("11.5", "14"), v("12", "13.5")]


@pytest.mark.parametrize("i", [0, 2])
def test_ends_cannot_be_deleted(editing: Editor, i: int) -> None:
    with pytest.raises(ValueError, match="only inner points"):
        editing.delete_point(i)


def test_rejected_delete_previews_the_line_without_the_point(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    """A line bent around the reflex corner C_1: without its second point it would leave the net."""
    editor = Editor(net)
    editor.click(v("10.5", "13"), cut("C_1-A_2"))
    editor.click(v("11.2", "12.8"), None)
    editor.click(v("11.5", "13.5"), None)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    before = positions(editor)
    rejection = editor.delete_point(1)
    assert rejection is not None
    assert rejection.segments == ((v("10.5", "13"), v("11.5", "13.5")),)
    assert rejection.preview is not None
    assert [p.position for p in rejection.preview] == [before[0], before[2], before[3]]
    assert positions(editor) == before  # nothing changed


def test_move_inner_point(editing: Editor) -> None:
    assert editing.move_point(1, editing.drag_target(1, v("11.3", "13.3"))) is None
    assert positions(editing)[1] == v("11.3", "13.3")


def test_rejected_move_changes_nothing_and_names_the_bad_segments(editing: Editor) -> None:
    before = positions(editing)
    rejection = editing.move_point(1, editing.drag_target(1, v("10.5", "13.5")))  # the empty corner
    assert rejection is not None
    target = v("10.5", "13.5")
    assert rejection.segments == ((before[0], target), (target, before[2]))
    assert positions(editing) == before


def test_endpoint_slides_along_its_cut_and_stops_at_its_end(editing: Editor) -> None:
    assert editing.drag_target(0, v("11.8", "14.3")).position == v("11.8", "14")  # projected onto the cut
    at_end = editing.drag_target(0, v("15", "14"))  # far beyond B_1
    assert at_end.position == Vec(12, 14)
    assert at_end.vertex is not None and at_end.vertex.position == Vec(12, 14)
    far_below = editing.drag_target(0, v("11.8", "5"))  # it never leaves its cut
    assert far_below.position == v("11.8", "14")


def test_endpoint_at_a_vertex_may_slide_along_either_cut(net: Net) -> None:
    editor = Editor(net)
    editor.click(Vec(11, 13), None, vertex_at(net, 11, 13))  # C_1: cuts C_1-A_1 and C_1-A_2 meet here
    editor.click(v("11.5", "12.5"), None)
    editor.click(Vec(12, 12), None, vertex_at(net, 12, 12))
    assert editor.drag_target(0, v("10.5", "13.1")).position == v("10.5", "13")
    assert editor.drag_target(0, v("11.1", "13.5")).position == v("11", "13.5")


def test_moving_an_endpoint_validates_its_segment(editing: Editor) -> None:
    assert editing.move_point(2, editing.drag_target(2, Vec(12, 14))) is None  # z up to the end of its cut: B_1
    before = positions(editing)
    assert before[2] == Vec(12, 14)
    rejection = editing.move_point(0, editing.drag_target(0, Vec(12, 14)))  # x to B_1 too: both ends at one point
    assert rejection is not None
    assert positions(editing) == before


def test_editing_only_in_cut_editing(net: Net, cut: Callable[[str], HalfEdge]) -> None:
    editor = Editor(net)
    with pytest.raises(RuntimeError, match="only be edited in CUT_EDITING"):
        editor.insert_midpoint(0)
    editor.click(v("11.5", "14"), cut("B_1-A_1"))
    with pytest.raises(RuntimeError, match="only be edited in CUT_EDITING"):
        editor.drag_target(0, v("11.8", "14"))


def fold_named(net: Net, a: Vec, b: Vec) -> HalfEdge:
    return next(he for he in net.fold_edges() if {he.origin.position, he.destination.position} == {a, b})


class TestFolds:
    def test_click_on_a_fold_puts_the_point_exactly_on_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        fold = fold_named(net, Vec(11, 13), Vec(12, 13))
        assert editor.click(v("11.3", "13.02"), None, None, fold) is None
        assert editor.cut_line is not None
        point = editor.cut_line.points[1]
        assert point.position == v("11.3", "13")
        assert point.fold is fold and not point.on_perimeter

    def test_dragging_an_inner_point_onto_a_fold(self, editing: Editor) -> None:
        fold = fold_named(editing.net, Vec(11, 13), Vec(12, 13))
        target = editing.drag_target(1, v("11.3", "13.03"), fold=fold)
        assert target.position == v("11.3", "13") and target.fold is fold
        assert editing.move_point(1, target) is None
        assert editing.drag_target(1, v("11.3", "13.3")).fold is None  # out of the hitbox: free again

    def test_end_of_a_fold_is_on_the_perimeter_so_rejected(self, editing: Editor) -> None:
        fold = fold_named(editing.net, Vec(11, 13), Vec(12, 13))
        target = editing.drag_target(1, v("10.9", "13.02"), fold=fold)  # beyond C_1: projected onto the end
        assert target.position == Vec(11, 13)
        assert editing.move_point(1, target) is not None


class TestInnerPointsStayOffThePerimeter:
    def test_release_over_a_perimeter_hitbox_is_rejected(self, editing: Editor) -> None:
        before = positions(editing)
        close = v("11.5", "13.98")  # strictly inside the net, but in the hitbox of the cut above
        target = editing.drag_target(1, close)
        rejection = editing.move_point(1, target, over_perimeter=True)
        assert rejection is not None
        assert rejection.segments == ((before[0], close), (close, before[2]))
        assert positions(editing) == before

    def test_the_same_position_is_fine_when_not_over_a_hitbox(self, editing: Editor) -> None:
        assert editing.move_point(1, editing.drag_target(1, v("11.6", "13.8"))) is None

    def test_endpoints_are_not_affected(self, editing: Editor) -> None:
        assert editing.move_point(0, editing.drag_target(0, v("11.8", "14")), over_perimeter=True) is None


class TestEndpointWalk:
    """The bug from session-20261108-190056-647-18738.log: an end on H_1-E_1, dragged down, stopped at E_1."""

    @pytest.fixture
    def line_to_h1_e1(self, net: Net, cut: Callable[[str], HalfEdge]) -> Editor:
        editor = Editor(net)
        editor.click(Vec(12, 13), None, vertex_at(net, 12, 13))  # D_1
        editor.click(v("11.047", "11.373"), cut("H_1-E_1"))
        assert editor.state is EditorState.CUT_EDITING
        return editor

    def test_past_the_end_of_the_cut_in_one_drag(self, line_to_h1_e1: Editor) -> None:
        target = line_to_h1_e1.drag_target(1, v("11.033", "10.713"))
        assert target.position == v("11", "10.713")
        assert target.vertex is None
        assert target.edge is not None and target.edge.region is not None and target.edge.region.face == 5

    def test_and_back_again(self, line_to_h1_e1: Editor) -> None:
        down = line_to_h1_e1.drag_target(1, v("11.033", "10.713"))
        back = line_to_h1_e1.drag_target(1, v("11.013", "11.293"), current=down)
        assert back.position == v("11", "11.293")

    def test_step_by_step_as_the_mouse_moves(self, line_to_h1_e1: Editor) -> None:
        current = None
        for y in ("11.2", "11.05", "11", "10.95", "10.8"):
            current = line_to_h1_e1.drag_target(1, v("11.02", y), current=current)
            assert current.position == v("11", y)

    def test_the_image_goes_around_the_corner_with_it(self, line_to_h1_e1: Editor) -> None:
        from cube_net.core.cutting import counterpart_image, endpoint_point

        net = line_to_h1_e1.net
        target = line_to_h1_e1.drag_target(1, v("11.033", "10.713"))
        image = counterpart_image(net, target)
        assert image is not None
        assert image.point == endpoint_point(net, target)
        assert image.position.x == 10 and F(12) < image.position.y < F(13)  # on E_2-A_2

    def test_stops_where_it_gets_no_closer(self, line_to_h1_e1: Editor) -> None:
        target = line_to_h1_e1.drag_target(1, v("9", "9"))  # towards the corner A_3 and no further
        assert target.position == Vec(11, 10)

    def test_snaps_to_a_vertex_in_whose_circle_the_mouse_is(self, line_to_h1_e1: Editor, net: Net) -> None:
        e1 = vertex_at(net, 11, 11)
        target = line_to_h1_e1.drag_target(1, v("11.02", "11.02"), vertex=e1)
        assert target.position == Vec(11, 11) and target.vertex is e1
        assert line_to_h1_e1.move_point(1, target) is None
        assert positions(line_to_h1_e1)[1] == Vec(11, 11)


class TestGlue:
    def cut_at(self, editor: Editor, a: Vec, b: Vec) -> HalfEdge:
        return next(
            he
            for he in editor.split().net.boundary_edges()
            if {he.origin.position, he.destination.position} == {a, b} and he not in editor.split().line_edges
        )

    def test_click_moves_the_other_half_and_goes_to_approving(self, editing: Editor) -> None:
        assert editing.display_net is editing.net
        assert editing.glue(self.cut_at(editing, v("11.5", "10"), Vec(12, 10))) is None
        assert editing.state is EditorState.CUT_APPROVING
        assert editing.display_net is not editing.net
        assert editing.rearranged is not None
        assert editing.rearranged.motion.t == Vec(0, -4)

    def test_counterpart_in_the_same_half_is_rejected_with_that_segment(self, editing: Editor) -> None:
        rejection = editing.glue(self.cut_at(editing, Vec(10, 12), Vec(11, 12)))
        assert rejection is not None
        assert set(rejection.segment) == {Vec(10, 12), Vec(11, 12)}
        assert editing.state is EditorState.CUT_EDITING

    def test_the_new_line_itself_means_nothing(self, editing: Editor) -> None:
        line_edge = next(iter(editing.split().line_edges))
        assert editing.glue(line_edge) is None
        assert editing.state is EditorState.CUT_EDITING

    def test_undo_goes_back_with_the_line_intact(self, editing: Editor) -> None:
        before = positions(editing)
        editing.glue(self.cut_at(editing, v("11.5", "10"), Vec(12, 10)))
        editing.undo()
        assert editing.state is EditorState.CUT_EDITING
        assert positions(editing) == before
        assert editing.display_net is editing.net

    def test_split_follows_the_line(self, editing: Editor) -> None:
        first = editing.split()
        assert editing.split() is first  # computed once
        assert editing.insert_midpoint(0) is None
        second = editing.split()
        assert second is not first
        assert any(w.position == v("11.5", "13.75") for w in second.net.vertices)


class TestApprove:
    def rearranged(self, editing: Editor) -> None:
        cut = next(
            he
            for he in editing.split().net.boundary_edges()
            if {he.origin.position, he.destination.position} == {v("11.5", "10"), Vec(12, 10)}
        )
        assert editing.glue(cut) is None

    def test_makes_it_the_current_net_and_goes_to_default(self, editing: Editor) -> None:
        self.rearranged(editing)
        old = editing.net
        assert editing.approved_cuts == 0
        editing.approve()
        assert editing.state is EditorState.DEFAULT
        assert editing.net is not old
        assert editing.display_net is editing.net
        assert editing.cut_line is None and editing.rearranged is None
        assert editing.approved_cuts == 1
        assert len(editing.net.vertices) == 20

    def test_nothing_to_approve(self, editing: Editor) -> None:
        with pytest.raises(RuntimeError, match="nothing to approve"):
            editing.approve()

    def test_the_next_cut_works_on_the_new_net(self, editing: Editor) -> None:
        self.rearranged(editing)
        editing.approve()
        new_cut = next(he for he in editing.net.boundary_edges() if he.origin.position == v("11.5", "9.5"))
        assert editing.click(v("11.75", "9.5"), new_cut) is None  # on y_2-z_2, which didn't exist before
        assert editing.state is EditorState.CUTTING


def on_cut_through(net: Net, a: Vec, b: Vec) -> HalfEdge:
    return next(he for he in net.boundary_edges() if {he.origin.position, he.destination.position} == {a, b})


class TestUndoRedo:
    """docs/idea.txt: every action can be undone and redone, in every state."""

    def state_of(self, editor: Editor) -> tuple[object, ...]:
        """All there is to the editor's state. Nets and rearrangements never change: they must be the same objects."""
        points = None if editor.cut_line is None else tuple(editor.cut_line.points)
        return editor.state, editor.net, points, editor.rearranged, editor.approved_cuts

    def bottom_of_face_5(self, editor: Editor) -> HalfEdge:
        return on_cut_through(editor.split().net, v("11.5", "10"), Vec(12, 10))

    def test_nothing_to_undo_or_redo_at_first(self, net: Net) -> None:
        editor = Editor(net)
        assert not editor.undo()
        assert not editor.redo()
        assert editor.state is EditorState.DEFAULT

    def test_a_whole_walk_there_and_back(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        """All five kinds of actions; every step back and forth gives exactly the state that was there."""
        editor = Editor(net)
        actions: list[Callable[[], object]] = [
            lambda: editor.click(v("11.5", "14"), cut("B_1-A_1")),  # the first point: CUTTING
            lambda: editor.click(v("11.5", "13.5"), None),
            lambda: editor.click(v("12", "13.5"), cut("D_1-B_1")),  # the closing point: CUT_EDITING
            lambda: editor.insert_midpoint(0),
            lambda: editor.move_point(1, editor.drag_target(1, v("11.6", "13.8"))),
            lambda: editor.delete_point(1),
            lambda: editor.glue(self.bottom_of_face_5(editor)),  # CUT_APPROVING
            lambda: editor.approve(),  # DEFAULT
        ]
        states = [self.state_of(editor)]
        for action in actions:
            assert action() is None
            states.append(self.state_of(editor))
        assert [s[0] for s in states] == [
            EditorState.DEFAULT,
            EditorState.CUTTING,
            EditorState.CUTTING,
            EditorState.CUT_EDITING,
            EditorState.CUT_EDITING,
            EditorState.CUT_EDITING,
            EditorState.CUT_EDITING,
            EditorState.CUT_APPROVING,
            EditorState.DEFAULT,
        ]

        assert editor.undo()  # the approval and the rearrangement together
        assert self.state_of(editor) == states[6]
        for i in range(5, -1, -1):
            assert editor.undo()
            assert self.state_of(editor) == states[i]
        assert not editor.undo()

        for i in range(1, 9):
            assert editor.redo()
            assert self.state_of(editor) == states[i]
        assert not editor.redo()

    def test_redo_after_undoing_an_approval_is_one_action_at_a_time(self, editing: Editor) -> None:
        editing.glue(self.bottom_of_face_5(editing))
        editing.approve()
        approved = editing.net
        editing.undo()
        assert editing.state is EditorState.CUT_EDITING
        assert editing.approved_cuts == 0
        editing.redo()
        assert editing.state is EditorState.CUT_APPROVING
        assert editing.rearranged is not None
        assert editing.display_net is editing.rearranged.net
        editing.redo()
        assert editing.state is EditorState.DEFAULT
        assert editing.net is approved
        assert editing.approved_cuts == 1

    def test_back_to_the_original_net_after_approving(self, editing: Editor) -> None:
        original = editing.net
        editing.glue(self.bottom_of_face_5(editing))
        editing.approve()
        editing.undo()
        assert editing.net is original

    def test_a_new_action_forgets_what_could_be_redone(self, editing: Editor) -> None:
        editing.insert_midpoint(0)
        editing.undo()
        assert editing.history.can_redo
        editing.insert_midpoint(1)
        assert not editing.history.can_redo
        assert not editing.redo()

    def test_an_overlapping_rearrangement_cannot_be_redone(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("12", "13.5"), cut("D_1-B_1"))
        editor.click(v("11", "11.5"), on_cut_through(net, Vec(11, 11), Vec(11, 12)))
        assert editor.state is EditorState.CUT_EDITING
        before = self.state_of(editor)[2]
        chosen = next(
            he
            for he in editor.split().net.boundary_edges()
            if he.origin.position.y == he.destination.position.y == 13
            and min(he.origin.position.x, he.destination.position.x) > 12
            and he not in editor.split().line_edges
        )
        assert editor.glue(chosen) is None
        assert editor.rearranged is not None and not editor.rearranged.valid
        assert editor.undo()
        assert editor.state is EditorState.CUT_EDITING
        assert self.state_of(editor)[2] == before
        assert not editor.redo()

    def test_the_split_follows_undo_and_redo(self, editing: Editor) -> None:
        split = editing.split()
        editing.insert_midpoint(0)
        editing.undo()
        assert editing.split() is not split  # worked out anew, for the line as it is now
        assert len(editing.split().line_edges) == len(split.line_edges)
        editing.redo()
        assert len(editing.split().line_edges) == len(split.line_edges) + 2  # a new segment: both of its half-edges

    def test_later_edits_do_not_change_what_was_remembered(self, editing: Editor) -> None:
        """Later edits work on the line as it is now; they must not leak into what was remembered."""
        before = positions(editing)
        editing.insert_midpoint(0)
        editing.undo()
        editing.insert_midpoint(1)
        editing.undo()
        assert positions(editing) == before

    def test_what_changes_nothing_is_not_an_action(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "12.5"), None)  # off the perimeter in DEFAULT
        assert editor.history.done_count == 0
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        editor.click(v("11.5", "13.5"), None)
        assert editor.history.done_count == 2
        assert editor.click(v("11.5", "14"), cut("B_1-A_1")) is not None  # rejected: ends at the start
        assert editor.history.done_count == 2
        editor.click(v("12", "13.5"), cut("D_1-B_1"))
        assert editor.history.done_count == 3
        editor.click(v("11.5", "13.7"), None)  # the line is closed
        assert editor.history.done_count == 3
        assert editor.move_point(1, editor.drag_target(1, v("11.5", "13.5"))) is None  # to where it is
        assert editor.history.done_count == 3
        assert editor.move_point(1, editor.drag_target(1, Vec(13, 13))) is not None  # off the net
        assert editor.glue(on_cut_through(editor.split().net, Vec(10, 12), Vec(11, 12))) is not None  # the same half
        assert editor.history.done_count == 3


class TestStraight:
    """SHIFT: the segment from the previous point is horizontal or vertical, whatever it snaps to."""

    Y = v("11.5", "13.5")

    def cutting(self, net: Net, cut: Callable[[str], HalfEdge]) -> Editor:
        editor = Editor(net)
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        editor.click(self.Y, None)
        return editor

    def test_free_point(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        assert editor.candidate(v("11.7", "13.4"), None, straight=True).position == v("11.7", "13.5")
        assert editor.candidate(v("11.6", "13.2"), None, straight=True).position == v("11.5", "13.2")

    def test_without_shift_nothing_changes(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        assert editor.candidate(v("11.7", "13.4"), None).position == v("11.7", "13.4")

    def test_click_creates_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        assert editor.click(v("11.7", "13.4"), None, straight=True) is None
        assert positions(editor)[-1] == v("11.7", "13.5")

    def test_click_ends_the_line_on_a_cut(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        assert editor.click(v("11.98", "13.45"), cut("D_1-B_1"), straight=True) is None
        assert editor.state is EditorState.CUT_EDITING
        assert positions(editor)[-1] == self.Y + Vec(F(1, 2), 0)

    def test_it_can_be_undone(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        editor.click(v("11.7", "13.4"), None, straight=True)
        editor.undo()
        assert positions(editor)[-1] == self.Y
        editor.redo()
        assert positions(editor)[-1] == v("11.7", "13.5")

    def test_vertex_on_its_line(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        b_1 = vertex_at(net, 12, 14)
        point = editor.candidate(v("11.99", "13.99"), None, b_1, straight=True)
        assert point.vertex is b_1 and point.position == Vec(12, 14)

    def test_vertex_off_its_line_is_ignored(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        point = editor.candidate(v("11.9", "13.45"), None, vertex_at(net, 12, 14), straight=True)
        assert point.vertex is None and point.position == v("11.9", "13.5")

    def test_vertex_off_its_line_leaves_the_cut_under_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        point = editor.candidate(v("11.99", "13.45"), cut("D_1-B_1"), None, straight=True)
        assert point.edge is not None and point.position == v("12", "13.5")

    def test_end_of_the_cut_is_its_vertex(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        editor.click(v("11.5", "13"), None, fold=fold_named(net, Vec(11, 13), Vec(12, 13)))
        point = editor.candidate(v("11.99", "13.01"), cut("D_1-B_1"), straight=True)
        assert point.position == Vec(12, 13) and point.vertex is not None

    def test_fold_across_its_line(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        fold = fold_named(net, Vec(11, 13), Vec(12, 13))
        point = editor.candidate(v("11.6", "13.01"), None, fold=fold, straight=True)
        assert point.fold is fold and point.position == v("11.5", "13")

    def test_fold_parallel_to_its_line_is_ignored(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.cutting(net, cut)
        point = editor.candidate(
            v("11.9", "13.45"), None, fold=fold_named(net, Vec(11, 13), Vec(12, 13)), straight=True
        )
        assert point.fold is None and point.position == v("11.9", "13.5")

    def test_along_the_fold_it_stands_on(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        fold = fold_named(net, Vec(11, 13), Vec(12, 13))
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        editor.click(v("11.5", "13"), None, fold=fold)
        point = editor.candidate(v("11.7", "13.01"), None, fold=fold, straight=True)
        assert point.fold is fold and point.position == v("11.7", "13")

    def test_slanted_cut_at_its_crossing_not_the_closest_point(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "14"), cut("B_1-A_1"))
        editor.click(v("12", "13.5"), cut("D_1-B_1"))
        edge = next(
            he
            for he in editor.split().net.boundary_edges()
            if {he.origin.position, he.destination.position} == {v("11.5", "10"), Vec(12, 10)}
        )
        assert editor.glue(edge) is None
        editor.approve()
        slanted = next(
            he
            for he in editor.net.boundary_edges()
            if he.origin.position.x != he.destination.position.x and he.origin.position.y != he.destination.position.y
        )
        a, b = slanted.origin.position, slanted.destination.position
        middle = (a + b) / 2
        anchor = middle - Vec(0, F(1, 2))
        editor.cut_line = CutLine([CutPoint(anchor)])
        point = editor.candidate(middle + Vec(F(1, 100), F(-1, 100)), slanted, straight=True)
        assert point.position == middle and point.edge is slanted

    class TestDragging:
        def test_the_first_point_goes_as_usual(self, editing: Editor) -> None:
            assert editing.drag_target(0, v("11.3", "14.2"), straight=True).position == v("11.3", "14")

        def test_an_inner_point(self, editing: Editor) -> None:
            assert editing.drag_target(1, v("11.7", "13.2"), straight=True).position == v("11.5", "13.2")
            assert editing.drag_target(1, v("11.8", "13.9"), straight=True).position == v("11.8", "14")

        def test_an_inner_point_on_a_fold(self, net: Net, editing: Editor) -> None:
            fold = fold_named(net, Vec(11, 13), Vec(12, 13))
            point = editing.drag_target(1, v("11.6", "13.01"), fold=fold, straight=True)
            assert point.fold is fold and point.position == v("11.5", "13")

        def test_the_segment_to_the_next_point_stays_free(self, editing: Editor) -> None:
            target = editing.drag_target(1, v("11.7", "13.2"), straight=True)
            assert editing.move_point(1, target) is None
            line = positions(editing)
            assert line[0].x == line[1].x
            assert line[1].x != line[2].x and line[1].y != line[2].y

        def test_the_last_point_stays_on_the_perimeter(self, editing: Editor) -> None:
            point = editing.drag_target(2, v("11.1", "13.4"), straight=True)
            assert point.position == v("11", "13.5") and point.edge is not None
            assert editing.move_point(2, point) is None
            assert positions(editing)[2] == v("11", "13.5")

        def test_the_last_point_at_a_vertex(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
            editor = Editor(net)
            editor.click(v("11.5", "14"), cut("B_1-A_1"))
            editor.click(v("11.5", "13"), None, fold=fold_named(net, Vec(11, 13), Vec(12, 13)))
            editor.click(Vec(12, 13), cut("D_1-B_1"))
            point = editor.drag_target(2, v("12.9", "13.1"), straight=True)
            assert point.position == Vec(13, 13) and point.vertex is not None

        def test_a_move_that_breaks_the_rules_is_still_rejected(self, editing: Editor) -> None:
            before = positions(editing)
            point = editing.drag_target(2, v("11.6", "13.9"), straight=True)  # back to the start of the line
            assert point.position == v("11.5", "14")
            assert editing.move_point(2, point) is not None
            assert positions(editing) == before


class TestLongSession:
    """Many generations of cuts, each starting on what the ones before made (docs/plan.md, M10)."""

    def point_on(self, cut: HalfEdge, rng: Random) -> Vec:
        a, b = cut.origin.position, cut.destination.position
        t = F(rng.randint(100, 900), 1000)
        return quantize(float(a.x + (b.x - a.x) * t), float(a.y + (b.y - a.y) * t))

    def try_a_cut(self, editor: Editor, rng: Random) -> None:
        first, last = rng.sample(editor.net.boundary_edges(), 2)
        if editor.click(self.point_on(first, rng), first) is not None:
            return
        if editor.click(self.point_on(last, rng), last) is not None or editor.state is not EditorState.CUT_EDITING:
            editor.undo()
            return
        split = editor.split()
        ids = [c.id for c in split.net.boundary_edges() if c not in split.line_edges | split.same_half_cuts]
        rng.shuffle(ids)
        for cut_id in ids[:8]:
            chosen = next(c for c in editor.split().net.half_edges if c.id == cut_id)
            if editor.glue(chosen) is None and editor.rearranged is not None:
                if editor.rearranged.valid:
                    editor.approve()
                    return
                editor.undo()
        editor.undo()
        editor.undo()

    def test_numbers_never_longer_than_the_limit_and_the_net_valid(self) -> None:
        """Crossings are exact, so numbers grow with the generations of cuts (to ~1000 digits by 30 of them): an action
        that would make one longer than the limit is refused, the net stays as it was."""
        rng = Random(7)
        editor = Editor(default_net())
        tries = 0
        while editor.approved_cuts < 30 and tries < 500:
            tries += 1
            self.try_a_cut(editor, rng)
        assert editor.approved_cuts == 30
        validate_net(editor.net)
        numbers = [n for v in editor.net.vertices for c in (v.position.x, v.position.y) for n in c.as_integer_ratio()]
        assert max(digits(n) for n in numbers) <= MAX_NUMBER_DIGITS


class TestTooLongNumbers:
    """An action that would make a number longer than `MAX_NUMBER_DIGITS` digits is refused, saying which point."""

    # A step that makes a point near x = 11.5 as long as it may be (its numerator: 2100 digits), while a point 2/5 or
    # 4/5 of it away (where the line crosses something) has one digit more.
    E = F(1, 7 * 10 ** (MAX_NUMBER_DIGITS - 2))

    def start(self, editor: Editor, cut: Callable[[str], HalfEdge]) -> None:
        assert editor.start_at(editor.point_on_cut(v("11.5", "14"), cut("B_1-A_1"))) is None

    def test_a_vertex(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        long = Vec(F(23, 2), 14 - F(1, 10**MAX_NUMBER_DIGITS))
        rejection = editor.start_at(CutPoint(long, cut("B_1-A_1")))
        assert rejection is not None and rejection.too_long is not None
        assert rejection.too_long.kind is TooLongKind.VERTEX and rejection.too_long.position == long
        assert rejection.too_long.number == LongNumber(Axis.Y, Part.NUMERATOR, MAX_NUMBER_DIGITS + 2)
        assert editor.state is EditorState.DEFAULT and not editor.history.can_undo  # nothing happened

    def test_the_end_where_the_line_is_cut_short(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        self.start(editor, cut)
        beyond = Vec(F(23, 2) + self.E, 9)  # fine itself; the line leaves the net at y = 10, x = 11.5 + 4/5 * E
        rejection = editor.add_point(CutPoint(beyond))
        assert rejection is not None and rejection.too_long is not None
        assert rejection.too_long.kind is TooLongKind.END
        assert rejection.too_long.position == Vec(F(23, 2) + self.E * F(4, 5), 10)
        assert rejection.too_long.edge is not None and rejection.too_long.number.digits > MAX_NUMBER_DIGITS
        assert positions(editor) == [v("11.5", "14")]  # the line as it was

    def test_where_the_line_crosses_a_fold(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        self.start(editor, cut)
        rejection = editor.add_point(CutPoint(Vec(F(23, 2) + self.E, F(23, 2))))  # inside, below the fold at y = 13
        assert rejection is not None and rejection.too_long is not None
        assert rejection.too_long.kind is TooLongKind.FOLD_CROSSING
        assert rejection.too_long.position == Vec(F(23, 2) + self.E * F(2, 5), 13)
        assert rejection.too_long.edge is not None

    def test_the_origin(self, net: Net) -> None:
        from cube_net.core.origin import Origin

        editor = Editor(net)
        long = Vec(F(1, 10**MAX_NUMBER_DIGITS), 0)
        rejection = editor.move_origin(Origin(long, long))
        assert rejection is not None and rejection.too_long is not None
        assert rejection.too_long.kind is TooLongKind.ORIGIN and editor.origin.position == Vec(0, 0)

    def test_short_numbers_are_fine(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        self.start(editor, cut)
        assert editor.add_point(CutPoint(Vec(F(23, 2) + self.E * 5, F(23, 2)))) is None  # a fifth of it: short again


class TestTypedPoints:
    """Points placed at typed coordinates (right click -> Place a vertex): exactly there, nothing rounded."""

    def test_the_line_starts_exactly_there(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        p = Vec(10, F(37, 3))  # between steps of 1/1000: a click would round it
        editor.start_at(editor.point_on_cut(p, cut("A_2-E_2")))
        assert positions(editor) == [p]
        assert editor.state is EditorState.CUTTING
        assert editor.undo() and editor.state is EditorState.DEFAULT  # one step of the history

    def test_a_start_on_the_net_is_refused(self, net: Net) -> None:
        """Off the perimeter, a line starts only off the net (`TestStartOffTheNet`)."""
        rejection = Editor(net).start_at(CutPoint(v("10.5", "12.5")))
        assert rejection is not None and rejection.problem is LineProblem.START_ON_THE_NET

    def test_a_start_out_of_default_is_a_mistake(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("11.5", "13.99"), cut("B_1-A_1"))
        with pytest.raises(ValueError, match="DEFAULT"):
            editor.start_at(CutPoint(v("11.5", "14.5")))

    def test_the_end_of_a_cut_is_its_vertex(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        point = Editor(net).point_on_cut(Vec(10, 13), cut("A_2-E_2"))
        assert point.vertex is not None and point.vertex.position == Vec(10, 13)

    def test_the_next_points_exactly_there(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("10", "12.5"), cut("A_2-E_2"))
        inner = Vec(F(31, 3), F(37, 3))
        assert editor.add_point(CutPoint(inner)) is None
        end = Vec(F(32, 3), 13)
        assert editor.add_point(editor.point_on_cut(end, cut("C_1-A_2"))) is None
        assert positions(editor) == [v("10", "12.5"), inner, end]
        assert editor.state is EditorState.CUT_EDITING

    def test_a_typed_point_breaking_the_rules_is_rejected(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("10", "12.5"), cut("A_2-E_2"))
        assert editor.add_point(CutPoint(v("10", "12.5"))) is not None  # the same point again
        assert positions(editor) == [v("10", "12.5")]

    def test_too_many_points(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        editor.click(v("10", "12.01"), cut("A_2-E_2"))
        for i in range(MAX_POINTS_AFTER_FIRST):
            x = F(1001, 100) + F(i, 100) * F(97, 100)
            y = F(1202, 100) if i % 2 else F(1298, 100)
            editor.click(Vec(x, y), None)
        assert editor.too_many_points(CutPoint(v("10.9", "12.5")))
        assert not editor.too_many_points(editor.point_on_cut(v("10.9", "13"), cut("C_1-A_2")))  # it may still end


class TestLockedSlope:
    """A locked slope: the segment from the last point goes that way; what it snaps to is where its line crosses it."""

    def started(self, net: Net, cut: Callable[[str], HalfEdge]) -> Editor:
        editor = Editor(net)
        editor.click(v("10", "12.5"), cut("A_2-E_2"))
        return editor

    def test_free_the_lines_point_nearest_the_mouse(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        point = editor.candidate(v("10.6", "12.9"), None, slope=Vec(2, 1))
        assert point == CutPoint(Vec(F(266, 25), F(641, 50)))

    def test_it_wins_over_shift(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        assert editor.candidate(v("10.6", "12.9"), None, straight=True, slope=Vec(2, 1)).position.y != F(25, 2)

    def test_a_cut_where_the_line_crosses_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        point = editor.candidate(v("10.3", "13"), cut("C_1-A_2"), slope=Vec(1, 1))
        assert point.position == v("10.5", "13") and point.edge is cut("C_1-A_2")  # not the mouse's 10.3

    def test_a_cut_the_line_misses(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        point = editor.candidate(v("10.8", "13"), cut("C_1-A_2"), slope=Vec(3, 1))  # crosses y = 13 at x = 11.5
        assert not point.on_perimeter

    def test_a_fold_where_the_line_crosses_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        fold = next(
            f for f in net.fold_edges() if {f.origin.position, f.destination.position} == {v("11", "12"), v("11", "13")}
        )
        point = editor.candidate(v("11", "12.6"), None, fold=fold, slope=Vec(4, 1))
        assert point == CutPoint(v("11", "12.75"), fold=fold)

    def test_a_vertex_the_crossing_of_its_cuts_nearest_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        c1 = vertex_at(net, 11, 13)
        point = editor.candidate(v("11", "13"), None, c1, slope=Vec(3, 2))
        # y = 12.5 + 2/3 (x - 10): on C_1-A_2 at x = 10.75 (0.25 from C_1), on A_1-C_1 at y = 79/6 (1/6 from it)
        assert point.position == Vec(11, F(79, 6)) and point.edge is cut("A_1-C_1")

    def test_a_vertex_on_the_line_is_that_vertex(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        c1 = vertex_at(net, 11, 13)
        point = editor.candidate(v("11", "13"), None, c1, slope=Vec(2, 1))
        assert point.vertex is c1

    def test_a_click_follows_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        assert editor.click(v("10.6", "12.9"), None, slope=Vec(2, 1)) is None
        assert positions(editor)[-1] == Vec(F(266, 25), F(641, 50))

    def test_a_drag_follows_it(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = self.started(net, cut)
        editor.click(v("10.5", "12.5"), None)
        editor.click(v("10.5", "13"), cut("C_1-A_2"))
        inner = editor.drag_target(1, v("10.9", "12.6"), slope=Vec(1, -1))
        assert inner.position == Vec(F(52, 5), F(121, 10))  # from (10, 12.5) going (1, -1): 0.4 along, nearest it
        end = editor.drag_target(2, v("10.4", "13"), slope=Vec(1, 1))
        assert end.on_perimeter and end.position == v("11", "13")  # from (10.5, 12.5) up-right: C_1


class TestMoveOrigin:
    def test_an_action_undone_and_redone(self, net: Net) -> None:
        from cube_net.core.history import ActionKind
        from cube_net.core.origin import DEFAULT_ORIGIN

        editor = Editor(net)
        moved = DEFAULT_ORIGIN.moved(Vec(11, 13), Vec(0, 0), "C_1")
        editor.move_origin(moved)
        assert editor.origin == moved and editor.snapshot().origin == moved
        entry = editor.history.next_undo()
        assert entry is not None and entry.kind is ActionKind.MOVE_ORIGIN
        assert editor.undo() and editor.origin == DEFAULT_ORIGIN
        assert editor.redo() and editor.origin == moved

    def test_where_it_is_already_is_no_action(self, net: Net) -> None:
        from cube_net.core.origin import DEFAULT_ORIGIN

        editor = Editor(net)
        editor.move_origin(DEFAULT_ORIGIN.moved(Vec(11, 13), Vec(11, 13), "C_1"))
        assert not editor.history.can_undo and editor.origin == DEFAULT_ORIGIN

    def test_it_stays_through_the_other_actions(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        from cube_net.core.origin import DEFAULT_ORIGIN

        editor = Editor(net)
        moved = DEFAULT_ORIGIN.moved(Vec(11, 13), Vec(0, 0), "C_1")
        editor.move_origin(moved)
        assert editor.click(v("11.5", "13.99"), cut("B_1-A_1")) is None
        assert editor.origin == moved
        assert editor.undo() and editor.origin == moved  # undoing the point leaves the origin
        assert editor.undo() and editor.origin == DEFAULT_ORIGIN


def test_a_refusal_says_which_rule_of_the_line_it_is() -> None:
    """Started at A_1 (11, 14): a point far off the net, (-5, -5), straight from there leaves the net at once. Off the
    net is fine as such: from a point inside, the line goes there, and ends where it leaves the net."""
    from cube_net.core.cutting import LineProblem

    def started() -> Editor:
        editor = Editor(default_net())
        a1 = next(vertex for vertex in editor.net.vertices if vertex.position == Vec(11, 14))
        assert editor.click(a1.position, None, vertex=a1) is None
        return editor

    editor = started()
    rejection = editor.add_point(CutPoint(Vec(-5, -5)))
    assert rejection is not None and rejection.problem is LineProblem.NOT_INTO_THE_NET
    rejection = editor.add_point(CutPoint(Vec(11, 14)))
    assert rejection is not None and rejection.problem is LineProblem.NO_LENGTH
    editor = started()
    assert editor.add_point(CutPoint(Vec(F(23, 2), F(27, 2)))) is None
    assert editor.add_point(CutPoint(Vec(-5, -5))) is None
    assert editor.state is EditorState.CUT_EDITING  # it ends where it leaves the net
    line = editor.cut_line
    assert line is not None
    rejection = editor.move_point(1, CutPoint(Vec(11, 14)))  # onto the first point
    assert rejection is not None and rejection.problem is LineProblem.NO_LENGTH


class TestStartFromImage:
    def test_only_with_just_the_first_point_on_a_cut(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        editor = Editor(net)
        assert editor.start_image() is None  # DEFAULT
        editor.click(v("11.5", "13.99"), cut("B_1-A_1"))
        assert editor.start_image() is not None
        editor.click(v("11.5", "13.5"), None)
        assert editor.start_image() is None  # a second point: too late
        with pytest.raises(ValueError):
            editor.start_from_image()

    def test_not_from_a_vertex(self, net: Net) -> None:
        editor = Editor(net)
        corner = vertex_at(net, 11, 14)
        editor.click(corner.position, None, corner)
        assert editor.start_image() is None

    def test_the_point_moves_there_and_back_undoably(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        from cube_net.core.cutting import endpoint_point

        editor = Editor(net)
        editor.click(v("11.5", "13.99"), cut("B_1-A_1"))
        assert editor.cut_line is not None
        first = editor.cut_line.points[0]
        image = editor.start_image()
        assert image is not None
        assert editor.start_from_image() is None
        assert editor.state is EditorState.CUTTING
        moved = editor.cut_line.points[0]
        assert len(editor.cut_line.points) == 1 and moved.position == image.position and moved.edge is image.edge
        assert endpoint_point(net, moved) == endpoint_point(net, first)  # the same point of the cube
        back = editor.start_image()
        assert back is not None and back.position == first.position
        assert editor.start_from_image() is None  # and back again
        assert positions(editor) == [first.position]
        assert editor.undo() and positions(editor) == [image.position]
        assert editor.undo() and positions(editor) == [first.position]
        assert editor.redo() and positions(editor) == [image.position]

    def test_the_line_goes_on_from_there(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        """From the middle of A_1-B_1 (the top of face 1) to its image on A_3-B_3 (the bottom of face 5), then up into
        face 5."""
        editor = Editor(net)
        editor.click(v("11.5", "13.99"), cut("B_1-A_1"))
        assert editor.start_from_image() is None
        assert editor.click(v("11.5", "10.5"), None) is None
        assert positions(editor) == [v("11.5", "10"), v("11.5", "10.5")]


class TestStartOffTheNet:
    """The line may start off the net (outside it, or in a hole: right click -> Start cut from here)."""

    def test_from_outside_across_face_1(self, net: Net) -> None:
        editor = Editor(net)
        assert editor.start_at(CutPoint(v("11.5", "14.5"))) is None  # above face 1
        assert editor.state is EditorState.CUTTING
        assert editor.click(v("11.5", "13.5"), None) is None  # into face 1 through its top cut
        assert editor.click(v("10.5", "13.5"), None) is None  # out through its left one: divided, cut short there
        assert editor.state is EditorState.CUT_EDITING
        assert positions(editor) == [v("11.5", "14.5"), v("11.5", "13.5"), v("11", "13.5")]
        split = editor.split()
        for cut in split.net.boundary_edges():
            if cut not in split.same_half_cuts and editor.glue(cut) is None:
                assert editor.rearranged is not None
                if editor.rearranged.valid:
                    break
                editor.undo()
        assert editor.rearranged is not None and editor.rearranged.valid
        editor.approve()
        assert editor.state is EditorState.DEFAULT
        validate_net(editor.net)

    def test_not_on_the_net(self, net: Net) -> None:
        editor = Editor(net)
        on_the_net = editor.start_at(CutPoint(v("11.5", "13.5")))
        assert on_the_net is not None and on_the_net.problem is LineProblem.START_ON_THE_NET
        on_a_cut = editor.start_at(CutPoint(v("11.5", "14")))  # on the perimeter, but not put on its cut
        assert on_a_cut is not None and on_a_cut.problem is LineProblem.ON_THE_PERIMETER
        assert editor.state is EditorState.DEFAULT and not editor.history.can_undo

    def test_undone_and_redone(self, net: Net) -> None:
        editor = Editor(net)
        editor.start_at(CutPoint(v("11.5", "14.5")))
        assert editor.undo() and editor.state is EditorState.DEFAULT
        assert editor.redo() and positions(editor) == [v("11.5", "14.5")]

    def test_its_first_point_cant_be_dragged_onto_the_net(self, net: Net) -> None:
        editor = Editor(net)
        editor.start_at(CutPoint(v("11.5", "14.5")))
        editor.click(v("11.5", "13.5"), None)
        editor.click(v("10.5", "13.5"), None)
        target = editor.drag_target(0, v("11.75", "13.75"))
        rejection = editor.move_point(0, target)
        assert rejection is not None and rejection.problem is LineProblem.START_ON_THE_NET
        assert editor.move_point(0, editor.drag_target(0, v("11.75", "14.5"))) is None  # elsewhere outside: fine
        assert positions(editor)[0] == v("11.75", "14.5")

    def test_its_first_point_has_no_image(self, net: Net) -> None:
        editor = Editor(net)
        editor.start_at(CutPoint(v("11.5", "14.5")))
        assert editor.start_image() is None

    def test_in_a_hole_of_the_cube_with_a_hole(self) -> None:
        """Its net has a square hole from (41, 59) to (43, 61): from its middle, through its side, into the net."""
        from cube_net.core.project.builtin_templates import cube_with_a_hole
        from cube_net.core.project.from_template import project_from_template

        holed = project_from_template(cube_with_a_hole()).state.net
        editor = Editor(holed)
        assert not holed.contains(Vec(42, 60))
        assert editor.start_at(CutPoint(Vec(42, 60))) is None
        assert editor.click(v("42", "61.5"), None) is None  # out of the hole, onto the net
        assert positions(editor) == [Vec(42, 60), v("42", "61.5")]


class TestGuidingLine:
    """y = 12.5 across the cross's arm: dots at x = 10 and 13 (cuts) and x = 11 and 12 (fold lines)."""

    def guided(self, net: Net) -> Editor:
        editor = Editor(net)
        assert editor.start_guide(v("8", "12.5")) is None
        assert editor.finish_guide(v("9", "12.5")) is None
        return editor

    def test_two_actions_undone_and_redone(self, net: Net) -> None:
        from cube_net.core.guide import Guide
        from cube_net.core.history import ActionKind

        editor = Editor(net)
        assert editor.start_guide(v("8", "12.5")) is None
        assert editor.state is EditorState.GUIDING and editor.guide_start == v("8", "12.5")
        assert editor.finish_guide(v("9", "12.5")) is None
        assert editor.state is EditorState.DEFAULT and editor.guide == Guide(v("8", "12.5"), Vec(1, 0))
        assert [e.kind for e in editor.history.done_entries()] == [ActionKind.START_GUIDE, ActionKind.FINISH_GUIDE]
        assert editor.undo() and editor.state is EditorState.GUIDING and editor.guide is None
        assert editor.undo() and editor.state is EditorState.DEFAULT and editor.guide_start is None
        assert editor.redo() and editor.redo() and editor.guide is not None

    def test_refused_points(self, net: Net) -> None:
        editor = Editor(net)
        off = editor.start_guide(Vec(100, 100))
        assert off is not None and off.problem is LineProblem.OFF_THE_SHEET
        editor.start_guide(v("8", "12.5"))
        same = editor.finish_guide(v("8", "12.5"))
        assert same is not None and same.problem is LineProblem.NO_LENGTH
        assert editor.state is EditorState.GUIDING

    def test_with_a_slope(self, net: Net) -> None:
        editor = Editor(net)
        editor.start_guide(Vec(11, 14))
        assert editor.finish_guide_with_slope(Vec(2, -1)) is None
        assert editor.guide is not None and editor.guide.direction == Vec(2, -1)

    def test_a_new_one_replaces_the_old_one_when_finished(self, net: Net) -> None:
        editor = self.guided(net)
        old = editor.guide
        editor.start_guide(v("8", "13.5"))
        assert editor.guide == old  # still there to snap to
        editor.finish_guide(v("9", "13.5"))
        assert editor.guide is not None and editor.guide.point == v("8", "13.5")

    def test_its_second_point_snaps(self, net: Net, cut: Callable[[str], HalfEdge]) -> None:
        from cube_net.core.guide import guide_dots

        editor = self.guided(net)
        dot = next(d for d in guide_dots(net, editor.guide) if d.position == v("11", "12.5"))  # type: ignore[arg-type]
        editor.start_guide(v("15", "15"))
        assert editor.guide_candidate(v("11.01", "12.49"), None, dot=dot) == v("11", "12.5")
        assert editor.guide_candidate(v("11.6", "14.01"), cut("B_1-A_1")) == v("11.6", "14")
        assert editor.guide_candidate(v("9.4", "12.51"), None, on_guide=True) == v("9.4", "12.5")
        assert editor.guide_candidate(v("13", "14.2"), None, straight=True) == v("13", "15")

    def test_the_cut_line_snaps_to_its_dots_and_to_it(self, net: Net) -> None:
        from cube_net.core.guide import guide_dots

        editor = self.guided(net)
        assert editor.guide is not None
        dots = {d.position: d for d in guide_dots(net, editor.guide)}
        assert editor.click(v("10.01", "12.47"), None, dot=dots[v("10", "12.5")]) is None  # a cut's dot: starts there
        assert editor.cut_line is not None and editor.cut_line.points[0].position == v("10", "12.5")
        assert editor.cut_line.points[0].on_perimeter
        assert editor.click(v("11.02", "12.5"), None, dot=dots[v("11", "12.5")]) is None  # a fold's dot
        assert editor.cut_line.points[1].position == v("11", "12.5") and editor.cut_line.points[1].fold is not None
        assert editor.click(v("11.5", "12.51"), None, on_guide=True) is None  # the line itself
        assert positions(editor)[2] == v("11.5", "12.5")

    def test_a_rearrangement_hides_it_and_undoing_it_brings_it_back(
        self, net: Net, cut: Callable[[str], HalfEdge]
    ) -> None:
        editor = self.guided(net)
        guide = editor.guide
        editor.click(v("11.5", "13.99"), cut("B_1-A_1"))
        editor.click(v("11.5", "13.5"), None)
        editor.click(v("11.99", "13.5"), cut("D_1-B_1"))
        split = editor.split()
        glued = next(
            c for c in split.net.boundary_edges() if c not in split.same_half_cuts and c not in split.line_edges
        )
        assert editor.glue(glued) is None and editor.state is EditorState.CUT_APPROVING
        assert editor.guide is None
        assert editor.undo() and editor.guide == guide

    def test_dragged_points_snap_to_dots_and_to_it(self, editing: Editor) -> None:
        """The corner cut of face 1 (from its top to its right side), with the guiding line x = 11.75: dots on the top
        cut (11.75, 14) and on the fold line C_1-D_1 (11.75, 13)."""
        from cube_net.core.guide import guide_dots

        editing.guide = Guide(v("11.75", "8"), Vec(0, 1))
        dots = {d.position: d for d in guide_dots(editing.net, editing.guide)}
        top, fold = dots[v("11.75", "14")], dots[v("11.75", "13")]
        assert editing.drag_target(0, v("11.74", "13.98"), dot=top).position == v("11.75", "14")
        moved = editing.drag_target(1, v("11.76", "13.02"), dot=fold)
        assert moved.position == v("11.75", "13") and moved.fold is fold.edge
        assert editing.drag_target(1, v("11.76", "13.4"), on_guide=True).position == v("11.75", "13.4")
