# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""`AppSettings`: settings of the application as a whole (not of a project), stored with `QSettings`."""

import datetime
import math
from dataclasses import fields, replace
from pathlib import Path

from PyQt6.QtCore import QByteArray, QSettings

from cube_net.core.body import CUBE
from cube_net.core.body.body import COLOR_PATTERN
from cube_net.core.style import stored_name
from cube_net.ui.i18n.language import Language
from cube_net.ui.sheet.view_place import LastView, ViewPlace
from cube_net.ui.sheet.zoom import DEFAULT_MAX_ZOOM, MAX_ZOOM_RANGE
from cube_net.ui.style import DEFAULT_STYLE, Style, StyleError, fitted

# Labels (A_1, x_2, ...) next to all vertices: they stay in the app (they tell apart vertices on the same face), on
# by default (in releases too).
DEFAULT_SHOW_VERTEX_LABELS = True

# The exact coordinates of the point under the mouse, next to it (the coordinates hint).
DEFAULT_SHOW_VERTEX_COORDINATES = True

# Session recording: a compact log of user input (one file per launch), so that problems can be reproduced exactly.
# Off unless the user switches it on (Settings -> Preferences), or starts it with the button above Logs.
DEFAULT_RECORD_SESSION = False

# The Bounds button blinks while the area is below the target (otherwise it's just green).
DEFAULT_BLINK_ON_SUCCESS = True

# Look for a newer version at the first start of every day.
DEFAULT_CHECK_UPDATES = True

_SHOW_VERTEX_LABELS = "debug/show_vertex_labels"
_SHOW_VERTEX_COORDINATES = "view/show_vertex_coordinates"
_RECORD_SESSION = "debug/record_session"
_BLINK_ON_SUCCESS = "view/blink_on_success"
_LAST_PROJECT = "project/last"
_LAST_VIEW_FILE = "project/last_view_file"
_LAST_VIEW = "project/last_view"
_WINDOW_GEOMETRY = "view/window_geometry"
_MAX_ZOOM = "view/max_zoom"
_SETTINGS_TAB = "view/settings_tab"
_SETTINGS_OPEN = "view/settings_open"
_INSTRUMENTS_SHOWN = "view/instruments_shown"
_LANGUAGE = "view/language"
_STYLE = "style/"
_MENU_ENTRY = "linux/menu_entry"
_CHECK_UPDATES = "updates/check"
_LAST_UPDATE_CHECK = "updates/last_check"
_SKIPPED_UPDATE = "updates/skipped"
_HELP_SHOWN = "help/shown_at_start"
_HELP_TAB = "help/tab"


class AppSettings:
    def __init__(self, settings: QSettings | None = None) -> None:
        self._settings = QSettings() if settings is None else settings

    @property
    def show_vertex_labels(self) -> bool:
        return self._bool(_SHOW_VERTEX_LABELS, DEFAULT_SHOW_VERTEX_LABELS)

    @show_vertex_labels.setter
    def show_vertex_labels(self, value: bool) -> None:
        self._settings.setValue(_SHOW_VERTEX_LABELS, value)

    @property
    def show_vertex_coordinates(self) -> bool:
        return self._bool(_SHOW_VERTEX_COORDINATES, DEFAULT_SHOW_VERTEX_COORDINATES)

    @show_vertex_coordinates.setter
    def show_vertex_coordinates(self, value: bool) -> None:
        self._settings.setValue(_SHOW_VERTEX_COORDINATES, value)

    @property
    def menu_entry(self) -> bool | None:
        """Linux, AppImage: whether the user wants Cube Net in the applications menu (None: not asked yet)."""
        if not self._settings.contains(_MENU_ENTRY):
            return None
        return self._bool(_MENU_ENTRY, False)

    @menu_entry.setter
    def menu_entry(self, value: bool) -> None:
        self._settings.setValue(_MENU_ENTRY, value)

    @property
    def record_session(self) -> bool:
        """Whether logging (session recording) starts by itself when the application starts."""
        return self._bool(_RECORD_SESSION, DEFAULT_RECORD_SESSION)

    @record_session.setter
    def record_session(self, value: bool) -> None:
        self._settings.setValue(_RECORD_SESSION, value)

    @property
    def blink_on_success(self) -> bool:
        return self._bool(_BLINK_ON_SUCCESS, DEFAULT_BLINK_ON_SUCCESS)

    @blink_on_success.setter
    def blink_on_success(self, value: bool) -> None:
        self._settings.setValue(_BLINK_ON_SUCCESS, value)

    @property
    def check_updates(self) -> bool:
        """Whether the app looks for a newer version by itself (at the first start of a day)."""
        return self._bool(_CHECK_UPDATES, DEFAULT_CHECK_UPDATES)

    @check_updates.setter
    def check_updates(self, value: bool) -> None:
        self._settings.setValue(_CHECK_UPDATES, value)

    @property
    def last_update_check(self) -> datetime.date | None:
        """The day of the last automatic check that worked (None: never, or not a date)."""
        try:
            return datetime.date.fromisoformat(str(self._settings.value(_LAST_UPDATE_CHECK, "")))
        except ValueError:
            return None

    @last_update_check.setter
    def last_update_check(self, day: datetime.date) -> None:
        self._settings.setValue(_LAST_UPDATE_CHECK, day.isoformat())

    @property
    def skipped_update(self) -> str | None:
        """The version the user turned down when the automatic check offered it: never offered again by it."""
        value = self._settings.value(_SKIPPED_UPDATE)
        return str(value) if value else None

    @skipped_update.setter
    def skipped_update(self, version: str) -> None:
        self._settings.setValue(_SKIPPED_UPDATE, version)

    @property
    def help_shown(self) -> bool:
        """Has Help -> Help been opened by itself at a start already (the first one with this setting)?"""
        return self._bool(_HELP_SHOWN, False)

    @help_shown.setter
    def help_shown(self, value: bool) -> None:
        self._settings.setValue(_HELP_SHOWN, value)

    @property
    def help_tab(self) -> str:
        """The name of Help -> Help's tab the user looked at last ("": none yet: the first one)."""
        return str(self._settings.value(_HELP_TAB, "", type=str))

    @help_tab.setter
    def help_tab(self, name: str) -> None:
        self._settings.setValue(_HELP_TAB, name)

    @property
    def language(self) -> Language:
        """The application's language (English if it's not one it knows)."""
        value = str(self._settings.value(_LANGUAGE, Language.ENGLISH.value, type=str))
        return next((language for language in Language if language.value == value), Language.ENGLISH)

    @language.setter
    def language(self, language: Language) -> None:
        self._settings.setValue(_LANGUAGE, language.value)

    @property
    def settings_open(self) -> bool:
        """Whether the settings panel was open when the user last showed or hid it (so that it's open at start). It's
        open at the very first start, so that the user sees what can be set."""
        return self._bool(_SETTINGS_OPEN, True)

    @settings_open.setter
    def settings_open(self, value: bool) -> None:
        self._settings.setValue(_SETTINGS_OPEN, value)

    @property
    def instruments_shown(self) -> bool:
        """Whether the instrument panel was shown when the user last showed or hid it (View → Instruments). Shown at
        the first start."""
        return self._bool(_INSTRUMENTS_SHOWN, True)

    @instruments_shown.setter
    def instruments_shown(self, value: bool) -> None:
        self._settings.setValue(_INSTRUMENTS_SHOWN, value)

    @property
    def settings_tab(self) -> str:
        """The name of the settings panel's tab the user looked at last ("": none yet)."""
        return str(self._settings.value(_SETTINGS_TAB, "", type=str))

    @settings_tab.setter
    def settings_tab(self, name: str) -> None:
        self._settings.setValue(_SETTINGS_TAB, name)

    @property
    def last_project(self) -> Path | None:
        """The file of the project the user worked on last, to reopen it at start."""
        value = self._settings.value(_LAST_PROJECT, "", type=str)
        return Path(value) if value else None

    @last_project.setter
    def last_project(self, path: Path | None) -> None:
        if path is None:
            self._settings.remove(_LAST_PROJECT)
        else:
            self._settings.setValue(_LAST_PROJECT, str(path))
        self._settings.sync()  # it matters most when the app doesn't get to end normally

    @property
    def last_view(self) -> LastView | None:
        """Where the view was when the app was closed last, and the file it showed. Anything wrong with what's stored
        gives None."""
        path = self._settings.value(_LAST_VIEW_FILE, "", type=str)
        try:
            x, y, scale = (float(part) for part in str(self._settings.value(_LAST_VIEW, "", type=str)).split())
        except ValueError:
            return None
        if not path or not all(math.isfinite(v) for v in (x, y, scale)) or scale <= 0:
            return None
        return LastView(Path(path), ViewPlace(x, y, scale))

    @last_view.setter
    def last_view(self, view: LastView | None) -> None:
        if view is None:
            self._settings.remove(_LAST_VIEW_FILE)
            self._settings.remove(_LAST_VIEW)
        else:
            place = view.place
            self._settings.setValue(_LAST_VIEW_FILE, str(view.path))
            self._settings.setValue(_LAST_VIEW, f"{place.x!r} {place.y!r} {place.scale!r}")
        self._settings.sync()

    @property
    def window_geometry(self) -> QByteArray | None:
        """The main window's size, place and state when the app was closed last (`QWidget.saveGeometry`)."""
        value = self._settings.value(_WINDOW_GEOMETRY)
        return value if isinstance(value, QByteArray) and not value.isEmpty() else None

    @window_geometry.setter
    def window_geometry(self, geometry: QByteArray) -> None:
        self._settings.setValue(_WINDOW_GEOMETRY, geometry)
        self._settings.sync()

    @property
    def max_zoom(self) -> int:
        """How far in the sheet can be zoomed: pixels per unit. A stored value that's out of range or not a number gives
        the default."""
        try:
            value = int(self._settings.value(_MAX_ZOOM, DEFAULT_MAX_ZOOM))
        except TypeError, ValueError:
            return DEFAULT_MAX_ZOOM
        low, high = MAX_ZOOM_RANGE
        return value if low <= value <= high else DEFAULT_MAX_ZOOM

    @max_zoom.setter
    def max_zoom(self, value: int) -> None:
        low, high = MAX_ZOOM_RANGE
        if not low <= value <= high:
            raise ValueError(f"the maximum zoom must be from {low} to {high} pixels per unit, got {value}")
        self._settings.setValue(_MAX_ZOOM, value)

    @property
    def legacy_style(self) -> Style | None:
        """Settings -> Style from before it belonged to documents (projects and templates saved before then open with
        it), if one was stored. Never written any more. A stored value that's missing, out of range or not what it
        should be gives that value's default (the others stay)."""
        if not any(self._settings.contains(_STYLE + stored_name(field.name)) for field in fields(Style)):
            return None
        values = {
            field.name: _read_style_value(
                field.name, self._settings.value(_STYLE + stored_name(field.name)), getattr(DEFAULT_STYLE, field.name)
            )
            for field in fields(Style)
        }
        try:
            return fitted(Style(**values))  # type: ignore[arg-type]  # saved before vertices had their least size
        except StyleError:
            return DEFAULT_STYLE

    @property
    def legacy_face_colors(self) -> tuple[str, ...] | None:
        """The face colours of Settings -> Style from before they belonged to projects (version 1.2.0 and earlier), if
        they were stored: projects saved then (without colours of their own) open with them. New projects don't: they
        get their body's colours. Never written any more."""
        stored = self._settings.value(_STYLE + "face_colors")
        if stored is None:
            return None
        colors = tuple(str(stored).upper().split(","))
        if len(colors) != len(CUBE.face_numbers) or not all(COLOR_PATTERN.fullmatch(c) for c in colors):
            return None
        return colors

    def _bool(self, key: str, default: bool) -> bool:
        return bool(self._settings.value(key, default, type=bool))


def _read_style_value(name: str, stored: object, fallback: object) -> object:
    """One value of a stored style, or `fallback` if it isn't a valid one."""
    if stored is None:
        return fallback
    try:
        if isinstance(fallback, tuple):
            value: object = tuple(str(stored).upper().split(","))
        elif isinstance(fallback, str):
            value = str(stored).upper()
        else:
            value = type(fallback)(stored)  # type: ignore[call-arg]
        replace(DEFAULT_STYLE, **{name: value})  # checks it
    except TypeError, ValueError:
        return fallback
    return value
