# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""Right click -> Place a vertex, in the main window: the menu and the window are answered from timers, as a user would
(each opens its own event loop)."""

from collections.abc import Callable
from fractions import Fraction as F
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from cube_net.core.editor import EditorState
from cube_net.core.geometry import Vec
from cube_net.ui.app_settings import AppSettings
from cube_net.ui.context_menu import ContextMenu
from cube_net.ui.main_window import MainWindow, format_coordinates
from cube_net.ui.sheet import net_style
from cube_net.ui.sheet.move_origin_window import MoveOriginWindow
from cube_net.ui.sheet.place_vertex_window import PlaceVertexWindow
from cube_net.ui.sheet.sheet_context_menu import GUIDING_LINE, PLACE_VERTEX, SET_SLOPE, START_CUT_HERE


def make(qtbot: QtBot, tmp_path: Path) -> MainWindow:
    settings = AppSettings(QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat))
    settings.record_session = False
    window = MainWindow(settings=settings, session_dir=tmp_path)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window


def inside(window: MainWindow) -> float:
    """Half a cut's hitbox, in units: that far inside an edge, a click lands on it."""
    return net_style.CUT_HITBOX_PX / 2 / window.sheet_view.scale_factor()


def open_menu() -> ContextMenu:
    menus = [menu for window in QApplication.topLevelWidgets() for menu in window.findChildren(ContextMenu)]
    shown = [menu for menu in menus if menu.is_open()]
    assert len(shown) == 1
    return shown[0]


def answer_menu(act: Callable[[ContextMenu], None]) -> list[bool]:
    """Once the menu is up, do this to it; tells whether its item was enabled."""
    enabled: list[bool] = []

    def answer() -> None:
        menu = open_menu()
        enabled.append(menu.items[0].enabled)
        act(menu)

    QTimer.singleShot(0, answer)
    return enabled


def choose(menu: ContextMenu) -> None:
    """Click "Place a vertex", as the user would."""
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.item_rect(0).center())


def close(menu: ContextMenu) -> None:
    QTest.keyClick(menu.window().windowHandle(), Qt.Key.Key_Escape)


def answer_window(act: Callable[[PlaceVertexWindow], None]) -> None:
    def answer() -> None:
        window = QApplication.activeModalWidget()
        assert isinstance(window, PlaceVertexWindow)
        act(window)

    QTimer.singleShot(50, answer)


def test_place_the_first_point_on_an_edge(qtbot: QtBot, tmp_path: Path) -> None:
    window = make(qtbot, tmp_path)

    def typed(dialog: PlaceVertexWindow) -> None:
        dialog.x.numerator.setText("34")
        dialog.x.denominator.setText("3")
        dialog.place_button.click()

    enabled = answer_menu(lambda menu: (answer_window(typed), choose(menu)))
    window.sheet_view.right_pressed.emit(11.5, 14 - inside(window))  # in the hitbox of the top edge of face 1
    assert enabled == [True]
    line = window.editor.cut_line
    assert line is not None and [p.position for p in line.points] == [Vec(F(34, 3), 14)]


def test_disabled_where_nothing_would_be_placed(qtbot: QtBot, tmp_path: Path) -> None:
    window = make(qtbot, tmp_path)
    in_a_face = answer_menu(close)
    window.sheet_view.right_pressed.emit(11.5, 13.5)  # DEFAULT, inside a face
    on_a_vertex = answer_menu(close)
    window.sheet_view.right_pressed.emit(10.0, 13.0)  # a vertex: both coordinates fixed
    assert in_a_face == on_a_vertex == [False]
    assert window.editor.cut_line is None


def test_no_menu_while_editing_without_a_drag_off_the_points(qtbot: QtBot, tmp_path: Path) -> None:
    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))
    view.left_pressed.emit(11.5, 13.5)
    view.left_pressed.emit(12 - inside(window), 13.5)
    assert window.editor.state is EditorState.CUT_EDITING
    view.right_pressed.emit(11.7, 13.8)  # no point there: returns at once, no menu to wait for
    assert window.findChildren(ContextMenu) == []


def test_a_drag_cancelled_puts_the_point_back(qtbot: QtBot, tmp_path: Path) -> None:
    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))
    view.left_pressed.emit(11.5, 13.5)
    view.left_pressed.emit(12 - inside(window), 13.5)
    for answer in (close, lambda menu: (answer_window(lambda dialog: dialog.reject()), choose(menu))):
        view.left_pressed.emit(11.5, 13.5)
        view.mouse_moved.emit(11.6, 13.6)
        assert window.cut_tool.dragging
        answer_menu(answer)
        view.right_pressed.emit(11.6, 13.6)
        assert not window.cut_tool.dragging
        line = window.editor.cut_line
        assert line is not None and line.points[1].position == Vec(F(23, 2), F(27, 2))  # back where it was


def test_a_drag_placed_ends_there(qtbot: QtBot, tmp_path: Path) -> None:
    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))
    view.left_pressed.emit(11.5, 13.5)
    view.left_pressed.emit(12 - inside(window), 13.5)
    view.left_pressed.emit(11.5, 13.5)
    view.mouse_moved.emit(11.6, 13.6)

    def typed(dialog: PlaceVertexWindow) -> None:
        dialog.y.numerator.setText("40")
        dialog.y.denominator.setText("3")
        dialog.place_button.click()

    answer_menu(lambda menu: (answer_window(typed), choose(menu)))
    view.right_pressed.emit(11.6, 13.6)
    assert not window.cut_tool.dragging
    line = window.editor.cut_line
    assert line is not None and line.points[1].position == Vec(F(58, 5), F(40, 3))


def test_not_in_the_help_animations(qtbot: QtBot) -> None:
    from PyQt6.QtCore import QSize

    from cube_net.ui.help.demo.demo_sheet import DemoSheet

    assert DemoSheet(QSize(560, 400)).workspace.context_menu is None


def test_while_the_window_is_open_the_mouse_shows_as_usual(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The footer's coordinates and the coordinates hint follow the mouse over the sheet; a dragged point stays put."""
    from PyQt6.QtCore import QPointF

    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))
    view.left_pressed.emit(11.5, 13.5)
    view.left_pressed.emit(12 - inside(window), 13.5)
    view.left_pressed.emit(11.5, 13.5)
    view.mouse_moved.emit(11.6, 13.6)
    seen: list[object] = []

    def look(dialog: PlaceVertexWindow) -> None:
        viewport = view.viewport()
        assert viewport is not None
        at = viewport.mapToGlobal(view.from_sheet(QPointF(10, 13)).toPoint())
        monkeypatch.setattr(view, "cursor_position", lambda: at)
        view.follow_tick()
        p = view.to_sheet(QPointF(viewport.mapFromGlobal(at)))
        seen.append((window.coords_label.text(), format_coordinates(p.x(), p.y())))
        seen.append(window.sheet_cursor.coordinates_hint.lines())
        seen.append(window.cut_tool.item.points()[1].position)  # the dragged point, where the drag had brought it
        dialog.reject()

    answer_menu(lambda menu: (answer_window(look), choose(menu)))
    view.right_pressed.emit(11.6, 13.6)
    (footer, expected), hint, dragged = seen
    assert footer == expected  # the footer follows the mouse
    assert hint == ["y: 13", "x: 10"]  # the vertex under the mouse
    assert dragged == Vec(F(58, 5), F(68, 5))  # it didn't follow the mouse to the vertex


def test_releasing_the_drags_button_with_the_menu_open(qtbot: QtBot, tmp_path: Path) -> None:
    """The left button, held for the drag, is released while the menu is open: the drag doesn't end (the point stays
    where it was brought), the menu stays, and its item can then be clicked."""
    from PyQt6.QtCore import QPointF

    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))
    view.left_pressed.emit(11.5, 13.5)
    view.left_pressed.emit(12 - inside(window), 13.5)
    view.left_pressed.emit(11.5, 13.5)
    view.mouse_moved.emit(11.6, 13.6)
    seen: list[bool] = []

    def release_then_choose(menu: ContextMenu) -> None:
        viewport = view.viewport()
        assert viewport is not None
        spot = view.from_sheet(QPointF(11.6, 13.6)).toPoint()
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=spot)
        seen.extend([menu.is_open(), window.cut_tool.dragging])
        answer_window(lambda dialog: dialog.reject())
        choose(menu)

    answer_menu(release_then_choose)
    view.right_pressed.emit(11.6, 13.6)
    assert seen == [True, True]
    line = window.editor.cut_line
    assert line is not None and line.points[1].position == Vec(F(23, 2), F(27, 2))  # cancelled: back where it was


def test_with_the_window_open_the_dashed_line_stays_on_its_edge(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtCore import QPointF

    window = make(qtbot, tmp_path)
    view = window.sheet_view
    view.left_pressed.emit(11.5, 14 - inside(window))  # the line starts at (11.5, 14)
    seen: list[object] = []

    def look(dialog: PlaceVertexWindow) -> None:
        viewport = view.viewport()
        assert viewport is not None
        beyond = viewport.mapToGlobal(view.from_sheet(QPointF(11.7, 12.5)).toPoint())  # below the edge's end
        monkeypatch.setattr(view, "cursor_position", lambda: beyond)
        view.follow_tick()
        seen.append(window.cut_tool.item.rubber_band())
        dialog.reject()

    answer_menu(lambda menu: (answer_window(look), choose(menu)))
    view.right_pressed.emit(12 - inside(window), 13.6)  # the edge x = 12, from y = 13 to 14
    assert seen == [(Vec(F(23, 2), 14), Vec(12, 13))]


def choose_item(i: int) -> Callable[[ContextMenu], None]:
    def click(menu: ContextMenu) -> None:
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.item_rect(i).center())

    return click


def answer_slope(y: str, x: str) -> None:
    from cube_net.ui.sheet.set_slope_window import SetSlopeWindow

    def answer() -> None:
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, SetSlopeWindow)
        dialog.y.setText(y)
        dialog.x.setText(x)
        dialog.set_button.click()

    QTimer.singleShot(50, answer)


class TestSetSlope:
    def test_disabled_where_theres_no_segment(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        items: list[list[bool]] = []

        def look(menu: ContextMenu) -> None:
            items.append([item.enabled for item in menu.items])
            close(menu)

        answer_menu(look)
        window.sheet_view.right_pressed.emit(11.5, 14 - inside(window))  # DEFAULT
        assert items == [[True, False, False, False, True]]  # no point there to move the origin by

    def test_set_while_cutting_said_and_escape_unlocks(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        view = window.sheet_view
        view.left_pressed.emit(11.5, 14 - inside(window))
        answer_menu(lambda menu: (answer_slope("-2", "1"), choose_item(1)(menu)))
        view.right_pressed.emit(11.7, 13.6)
        assert window.cut_tool.slope() == Vec(1, -2)
        assert window.slope_label.isVisible()
        assert window.slope_label.text() == "Slope locked: y -2, x 1 (until the point is placed; Escape unlocks)"
        window.unlock_slope_action.trigger()  # Escape
        assert window.cut_tool.slope() is None and not window.slope_label.isVisible()
        assert not window.unlock_slope_action.isEnabled()  # Escape means nothing else meanwhile

    def test_set_during_a_drag_goes_on_until_a_click(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        view = window.sheet_view
        view.left_pressed.emit(11.5, 14 - inside(window))
        view.left_pressed.emit(11.5, 13.5)
        view.left_pressed.emit(12 - inside(window), 13.5)
        view.left_pressed.emit(11.5, 13.5)  # Y
        view.mouse_moved.emit(11.6, 13.6)
        answer_menu(lambda menu: (answer_slope("-2", "1"), choose_item(1)(menu)))
        view.right_pressed.emit(11.6, 13.6)
        assert window.cut_tool.dragging and window.cut_tool.slope() == Vec(1, -2)
        view.mouse_moved.emit(11.7, 13.4)  # no button held: it follows, along the slope
        view.left_pressed.emit(11.7, 13.4)
        line = window.editor.cut_line
        assert line is not None and not window.cut_tool.dragging and window.cut_tool.slope() is None
        assert (line.points[1].position - Vec(F(23, 2), 14)).cross(Vec(1, -2)) == 0

    def test_cancel_in_place_a_vertex_unlocks(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        view = window.sheet_view
        view.left_pressed.emit(11.5, 14 - inside(window))
        window.cut_tool.lock_slope(Vec(1, -2))
        answer_menu(lambda menu: (answer_window(lambda dialog: dialog.reject()), choose(menu)))
        view.right_pressed.emit(11.6, 13.6)
        assert window.cut_tool.slope() is None


def test_the_drag_after_set_slope_ends_with_a_real_click_anywhere(qtbot: QtBot, tmp_path: Path) -> None:
    """Through the sheet's own presses (which pan wherever nothing claims them): a click on an empty spot of a face,
    after Escape too, puts the point."""
    from PyQt6.QtCore import QPointF

    for unlock_first in (False, True):
        window = make(qtbot, tmp_path / str(unlock_first))
        view = window.sheet_view
        view.left_pressed.emit(11.5, 14 - inside(window))
        view.left_pressed.emit(11.5, 13.5)
        view.left_pressed.emit(12 - inside(window), 13.5)
        view.left_pressed.emit(11.5, 13.5)
        view.mouse_moved.emit(11.6, 13.6)
        answer_menu(lambda menu: (answer_slope("-2", "1"), choose_item(1)(menu)))
        view.right_pressed.emit(11.6, 13.6)
        assert window.cut_tool.dragging
        if unlock_first:
            window.unlock_slope_action.trigger()  # Escape: unlocked, the drag goes on
            assert window.cut_tool.dragging
        viewport = view.viewport()
        assert viewport is not None
        spot = view.from_sheet(QPointF(11.7, 13.4)).toPoint()  # no point, no circle, no cut there
        QTest.mouseMove(viewport, spot)
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=spot)
        assert not window.cut_tool.dragging and not view.is_panning()
        line = window.editor.cut_line
        assert line is not None and line.points[1].position != Vec(F(23, 2), F(27, 2))  # it moved, and stays


class TestMoveTheOrigin:
    """Right click on a drawn point -> Move the origin: the point gets the typed coordinates, nothing else moves."""

    @staticmethod
    def answer(act: Callable[[ContextMenu], None]) -> list[list[bool]]:
        """Once the menu is up, do this to it; tells which of its items were enabled."""
        enabled: list[list[bool]] = []

        def answer() -> None:
            menu = open_menu()
            enabled.append([item.enabled for item in menu.items])
            act(menu)

        QTimer.singleShot(0, answer)
        return enabled

    @staticmethod
    def type_coordinates(y: tuple[str, str], x: tuple[str, str], accept: bool = True) -> list[Vec]:
        """Once the window is up, type y and x (numerator, denominator); it tells what it started with."""
        started: list[Vec] = []

        def answer() -> None:
            dialog = QApplication.activeModalWidget()
            assert isinstance(dialog, MoveOriginWindow)
            started.append(dialog.coordinates() or Vec(0, 0))
            dialog.y.numerator.setText(y[0])
            dialog.y.denominator.setText(y[1])
            dialog.x.numerator.setText(x[0])
            dialog.x.denominator.setText(x[1])
            (dialog.move_button if accept else dialog.cancel_button).click()

        QTimer.singleShot(50, answer)
        return started

    def move(self, window: MainWindow, at: tuple[float, float], y: tuple[str, str], x: tuple[str, str]) -> list[Vec]:
        started = self.type_coordinates(y, x)
        self.answer(choose_item(2))
        window.sheet_view.right_pressed.emit(*at)
        return started

    def test_a_vertex_gets_the_typed_coordinates(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        c1 = Vec(11, 13)
        started = self.move(window, (11.0, 13.0), ("-1", "2"), ("5", "1"))
        assert started == [c1]  # the hint's coordinates
        origin = window.editor.origin
        assert origin.shown(c1) == Vec(5, F(-1, 2))
        assert origin.shown(Vec(12, 13)) == Vec(6, F(-1, 2))  # a parallel shift
        assert origin.name == "C_1"
        assert window.is_dirty
        window.sheet_view.mouse_moved.emit(11.0, 13.0)
        assert window.coords_label.text() == format_coordinates(5, -0.5)
        assert window.sheet_cursor.coordinates() == Vec(5, F(-1, 2))

    def test_the_items_over_a_point_and_elsewhere(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        view = window.sheet_view
        on_vertex = self.answer(close)
        view.right_pressed.emit(11.0, 13.0)
        assert on_vertex == [[False, False, True, False, True]]
        menu = window.workspace.context_menu
        assert menu is not None and menu.offered_at(11.5, 13.5)  # inside the net: Guiding line (2026-11-30)
        view.left_pressed.emit(11.5, 14 - inside(window))
        view.left_pressed.emit(11.5, 13.5)
        view.left_pressed.emit(12 - inside(window), 13.5)
        on_a_line_point = self.answer(close)
        view.right_pressed.emit(11.5, 13.5)  # CUT_EDITING, no drag: only this item
        assert on_a_line_point == [[False, False, True, False, False]]
        assert not menu.offered_at(11.8, 13.2)  # CUT_EDITING away from the points: nothing to choose, no menu
        view.left_pressed.emit(11.5, 13.5)
        view.mouse_moved.emit(11.6, 13.6)
        dragging = self.answer(close)
        view.right_pressed.emit(11.6, 13.6)
        assert dragging[0][2] is False  # never while dragging

    def test_cancel_and_the_same_coordinates_change_nothing(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        self.type_coordinates(("7", "1"), ("7", "1"), accept=False)
        self.answer(choose_item(2))
        window.sheet_view.right_pressed.emit(11.0, 13.0)
        self.move(window, (11.0, 13.0), ("13", "1"), ("11", "1"))
        assert window.editor.origin.position == Vec(0, 0)
        assert not window.editor.history.can_undo

    def test_undo_and_redo_tell_the_points_coordinates(
        self, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        told: list[tuple[str | None, Vec]] = []
        monkeypatch.setattr(
            "cube_net.ui.main_window.tell_origin_moved", lambda _parent, name, at: told.append((name, at))
        )
        window = make(qtbot, tmp_path)
        self.move(window, (11.0, 13.0), ("0", "1"), ("0", "1"))
        assert told == []  # not when it's moved
        window.undo_action.trigger()
        assert window.editor.origin.position == Vec(0, 0)
        window.redo_action.trigger()
        assert window.editor.origin.position == Vec(11, 13)
        assert told == [("C_1", Vec(11, 13)), ("C_1", Vec(0, 0))]

    def test_place_a_vertex_types_from_the_origin(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        self.move(window, (11.0, 13.0), ("0", "1"), ("0", "1"))  # C_1 is (0, 0)
        started: list[Vec] = []

        def typed(dialog: PlaceVertexWindow) -> None:
            started.append(Vec(dialog.x.value() or 0, dialog.y.value() or 0))
            dialog.x.numerator.setText("1")
            dialog.x.denominator.setText("2")
            dialog.place_button.click()

        answer_menu(lambda menu: (answer_window(typed), choose(menu)))
        window.sheet_view.right_pressed.emit(11.25, 14 - inside(window))  # the top edge of face 1, y = 14
        assert started == [Vec(F(1, 4), 1)]
        line = window.editor.cut_line
        assert line is not None and [p.position for p in line.points] == [Vec(F(23, 2), 14)]


class TestStartCutFromHere:
    """The line's only point jumps to its image on the counterpart (A_1-B_1's middle and A_3-B_3's, of the cross)."""

    def started(self, qtbot: QtBot, tmp_path: Path) -> MainWindow:
        window = make(qtbot, tmp_path)
        window.sheet_view.left_pressed.emit(11.5, 14 - inside(window))  # the middle of the top edge of face 1
        assert window.editor.start_image() is not None
        return window

    def items(self, window: MainWindow, x: float, y: float) -> list[tuple[str, bool]]:
        found: list[tuple[str, bool]] = []

        def look(menu: ContextMenu) -> None:
            found.extend((item.text, item.enabled) for item in menu.items)
            close(menu)

        QTimer.singleShot(0, lambda: look(open_menu()))
        window.sheet_view.right_pressed.emit(x, y)
        return found

    @staticmethod
    def points(window: MainWindow) -> list[Vec]:
        line = window.editor.cut_line
        assert line is not None
        return [p.position for p in line.points]

    def start_here(self, window: MainWindow, x: float, y: float) -> None:
        def pick(menu: ContextMenu) -> None:
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.item_rect(START_CUT_HERE).center())

        QTimer.singleShot(0, lambda: pick(open_menu()))
        window.sheet_view.right_pressed.emit(x, y)

    def test_enabled_on_the_image_only(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.started(qtbot, tmp_path)
        on_image = self.items(window, 11.5, 10)
        assert on_image[START_CUT_HERE] == ("Start cut from here", True)
        assert len(on_image) == GUIDING_LINE + 1  # a project has no Assign label
        beside = self.items(window, 11.5, 10 + 3 * inside(window) + 0.3)  # on the net, off the image
        assert beside[START_CUT_HERE] == ("Start cut from here", False)

    def test_disabled_without_a_line_and_after_the_second_point(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        assert self.items(window, 11.5, 14 - inside(window))[START_CUT_HERE][1] is False  # DEFAULT
        window.sheet_view.left_pressed.emit(11.5, 14 - inside(window))
        window.sheet_view.left_pressed.emit(11.5, 13.5)
        assert window.editor.start_image() is None
        assert self.items(window, 11.5, 10)[START_CUT_HERE][1] is False

    def test_back_and_forth_and_undone(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.started(qtbot, tmp_path)
        self.start_here(window, 11.5, 10)
        assert self.points(window) == [Vec(F(23, 2), 10)]
        self.start_here(window, 11.5, 14)  # and back
        assert self.points(window) == [Vec(F(23, 2), 14)]
        window.undo_action.trigger()
        assert self.points(window) == [Vec(F(23, 2), 10)]
        assert window.is_dirty
        window.sheet_view.left_pressed.emit(11.5, 10.5)  # the line goes on from there
        assert window.editor.state is EditorState.CUTTING
        assert self.points(window) == [Vec(F(23, 2), 10), Vec(F(23, 2), F(21, 2))]

    def test_the_image_grows_under_the_mouse(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.started(qtbot, tmp_path)
        item = window.cut_tool.item
        window.sheet_view.mouse_moved.emit(11.5, 10)
        assert item.hovered_image() == Vec(F(23, 2), 10)
        before = window.sheet_view.viewport().grab().toImage()
        window.sheet_view.mouse_moved.emit(13.5, 12.5)
        assert item.hovered_image() is None
        after = window.sheet_view.viewport().grab().toImage()
        assert before != after
        window.sheet_view.mouse_moved.emit(11.5, 10)
        window.ruler_action.setChecked(True)
        window.sheet_view.mouse_moved.emit(11.5, 10)
        assert item.hovered_image() is None  # the ruler takes the mouse


class TestStartOffTheNet:
    """DEFAULT, a right click off the net (above face 1 of the cross, or in a hole): the line can start there."""

    def items(self, window: MainWindow, x: float, y: float) -> list[bool]:
        found: list[bool] = []

        def look(menu: ContextMenu) -> None:
            found.extend(item.enabled for item in menu.items)
            close(menu)

        QTimer.singleShot(0, lambda: look(open_menu()))
        window.sheet_view.right_pressed.emit(x, y)
        return found

    def test_the_menu_opens_there(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        assert self.items(window, 11.5, 14.5) == [True, False, False, True, True]  # and Guiding line
        menu = window.workspace.context_menu
        assert menu is not None and menu.offered_at(11.5, 13.5)  # on the net: Guiding line only

    def test_start_cut_from_here(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)

        def pick(menu: ContextMenu) -> None:
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.item_rect(START_CUT_HERE).center())

        QTimer.singleShot(0, lambda: pick(open_menu()))
        window.sheet_view.right_pressed.emit(11.5, 14.5)
        line = window.editor.cut_line
        assert line is not None and [p.position for p in line.points] == [Vec(F(23, 2), F(29, 2))]
        assert window.editor.state is EditorState.CUTTING and not line.points[0].on_perimeter
        window.sheet_view.left_pressed.emit(11.5, 13.5)  # into face 1
        window.sheet_view.left_pressed.emit(10.5, 13.5)  # out of it on the left: the line is finished
        assert window.editor.state is EditorState.CUT_EDITING
        window.undo_action.trigger()
        window.undo_action.trigger()
        window.undo_action.trigger()
        assert window.editor.state is EditorState.DEFAULT

    def test_place_a_vertex_starts_it_at_typed_coordinates(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)

        def typed(dialog: PlaceVertexWindow) -> None:
            dialog.x.numerator.setText("47")
            dialog.x.denominator.setText("4")
            dialog.place_button.click()

        enabled = answer_menu(lambda menu: (answer_window(typed), choose(menu)))
        window.sheet_view.right_pressed.emit(11.5, 14.5)
        assert enabled == [True]
        line = window.editor.cut_line
        assert line is not None and [p.position for p in line.points] == [Vec(F(47, 4), F(29, 2))]

    def test_place_a_vertex_typed_on_the_net_is_refused(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        said: list[str] = []

        def typed(dialog: PlaceVertexWindow) -> None:
            dialog.y.numerator.setText("27")
            dialog.y.denominator.setText("2")
            dialog.place_button.click()
            said.append(dialog.message.text())
            dialog.reject()

        answer_menu(lambda menu: (answer_window(typed), choose(menu)))
        window.sheet_view.right_pressed.emit(11.5, 14.5)
        assert said == ["Cut should not start inside the network."]
        assert window.editor.cut_line is None


class TestGuidingLine:
    """Right click -> Guiding line (DEFAULT), on the cross: y = 12.5 across its arm has dots at x = 10, 13 (cuts) and
    x = 11, 12 (fold lines)."""

    @staticmethod
    def pick(item: int) -> list[list[bool]]:
        enabled: list[list[bool]] = []

        def go(menu: ContextMenu) -> None:
            enabled.append([i.enabled for i in menu.items])
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.item_rect(item).center())

        QTimer.singleShot(0, lambda: go(open_menu()))
        return enabled

    @staticmethod
    def typed(y: tuple[str, str] | None = None, x: tuple[str, str] | None = None) -> list[bool]:
        """Type into Place a vertex and place; tells which coordinates could be typed (y, x)."""
        typeable: list[bool] = []

        def act(dialog: PlaceVertexWindow) -> None:
            typeable.extend([dialog.y.numerator.isEnabled(), dialog.x.numerator.isEnabled()])
            for row, value in ((dialog.y, y), (dialog.x, x)):
                if value is not None:
                    row.numerator.setText(value[0])
                    row.denominator.setText(value[1])
            dialog.place_button.click()

        answer_window(act)
        return typeable

    def guided(self, qtbot: QtBot, tmp_path: Path) -> MainWindow:
        window = make(qtbot, tmp_path)
        self.typed(y=("25", "2"), x=("8", "1"))
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(8.0, 12.0)  # off the net: both coordinates typed
        assert window.editor.guide_start == Vec(8, F(25, 2))
        window.sheet_view.left_pressed.emit(9.0, 12.5)
        guide = window.editor.guide
        assert guide is not None and guide.contains(Vec(0, F(25, 2))) and guide.direction.y == 0
        return window

    def test_inside_the_net_it_is_the_only_item(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        self.typed(y=("27", "2"), x=("47", "4"))
        enabled = self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.75, 13.5)  # inside face 1
        assert enabled == [[False, False, False, False, True]]
        assert window.editor.state is EditorState.GUIDING and window.editor.guide_start == Vec(F(47, 4), F(27, 2))

    def test_at_a_vertex_at_once(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.0, 13.0)  # C_1, inside the net
        assert window.editor.guide_start == Vec(11, 13)

    def test_on_a_cut_one_coordinate(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        typeable = self.typed(x=("23", "2"))
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.3, 14 - inside(window))  # the top cut of face 1
        assert window.editor.guide_start == Vec(F(23, 2), 14)
        assert typeable.count(True) == 1  # y follows from x

    def test_a_click_set_slope_or_place_a_vertex_finishes_it(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.guided(qtbot, tmp_path)  # a click
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.0, 13.0)
        answer_slope("1", "2")
        self.pick(SET_SLOPE)
        window.sheet_view.right_pressed.emit(14.0, 14.0)
        assert window.editor.state is EditorState.DEFAULT
        assert window.editor.guide is not None and window.editor.guide.direction == Vec(2, 1)
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.0, 13.0)
        self.typed(y=("16", "1"), x=("15", "1"))
        self.pick(PLACE_VERTEX)
        window.sheet_view.right_pressed.emit(15.0, 17.5)  # off the guiding line there is (else bound to it)
        assert window.editor.guide is not None and window.editor.guide.direction == Vec(4, 3)

    def test_undone_step_by_step(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.guided(qtbot, tmp_path)
        window.undo_action.trigger()
        assert window.editor.state is EditorState.GUIDING and window.cut_tool.guide_item.dots() == ()
        window.undo_action.trigger()
        assert window.editor.state is EditorState.DEFAULT and window.editor.guide_start is None
        window.redo_action.trigger()
        window.redo_action.trigger()
        assert len(window.cut_tool.guide_item.dots()) == 4

    def test_its_dots_grow_and_the_cut_snaps_to_them(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.guided(qtbot, tmp_path)
        view, item = window.sheet_view, window.cut_tool.guide_item
        near = 2 / view.scale_factor()  # 2 pixels away
        view.mouse_moved.emit(10.0 + near, 12.5 + near)
        assert item.hovered_dot() == Vec(10, F(25, 2))
        view.left_pressed.emit(10.0 + near, 12.5 + near)  # on the cut there, but the dot wins
        line = window.editor.cut_line
        assert line is not None and line.points[0].position == Vec(10, F(25, 2)) and line.points[0].on_perimeter
        view.left_pressed.emit(11.0 + near, 12.5 - near)  # the dot on the fold line x = 11
        assert line.points[1].position == Vec(11, F(25, 2)) and line.points[1].fold is not None
        view.left_pressed.emit(11.5, 12.5 + near)  # the guiding line itself
        assert line.points[2].position == Vec(F(23, 2), F(25, 2))

    def test_the_mouse_is_an_arrow_while_it_is_made(self, qtbot: QtBot, tmp_path: Path) -> None:
        from cube_net.ui.sheet.cursors import CursorKind

        window = make(qtbot, tmp_path)
        self.pick(GUIDING_LINE)
        window.sheet_view.right_pressed.emit(11.0, 13.0)
        assert window.cut_tool.cursor_at(11.5, 14.0) is CursorKind.ARROW
        assert window.cut_tool.claims(30.0, 30.0)  # any click makes it: no panning

    def test_gone_when_glued_and_back_when_undone(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = self.guided(qtbot, tmp_path)
        view = window.sheet_view
        view.left_pressed.emit(11.5, 14 - inside(window))
        view.left_pressed.emit(11.5, 13.5)
        view.left_pressed.emit(12 - inside(window), 13.5)
        assert window.editor.state is EditorState.CUT_EDITING
        view.left_pressed.emit(11.75, 10 + inside(window))  # the bottom cut of face 5, beyond the image: glue
        assert window.editor.state is EditorState.CUT_APPROVING
        assert window.cut_tool.guide_item.across() is None
        window.undo_action.trigger()
        assert window.cut_tool.guide_item.across() is not None

    def test_disabled_while_cutting(self, qtbot: QtBot, tmp_path: Path) -> None:
        window = make(qtbot, tmp_path)
        window.sheet_view.left_pressed.emit(11.5, 14 - inside(window))
        menu = window.workspace.context_menu
        assert menu is not None
        assert [i.enabled for i in menu.items_at(11.5, 13.5)][GUIDING_LINE] is False
