# Copyright (C) 2026 Viktor Podust
# SPDX-License-Identifier: GPL-3.0-or-later

"""Colours used by the UI (docs/idea.txt; docs/plan.md, section 6.5).

The README's animation shows these colours (but the faces' and the grid's: its project has its own): after changing
one here, run scripts/make_readme_animation.py.
"""

from collections.abc import Sequence
from types import MappingProxyType

from PyQt6.QtGui import QColor

from cube_net.core.body import CUBE, Body
from cube_net.core.body.cube import FACE_COLORS as CUBE_FACE_COLORS

# Background of the main area around the sheet.
MAIN_AREA = QColor("#9AA0A6")

SHEET = QColor("#FFFFFF")
SHEET_BORDER = QColor("#5F6368")

# Thin light-grey 1x1 grid on the sheet.
GRID = QColor("#D3D3D3")

# The open project's face colours (face k: FACE_COLORS[k]); `set_face_colors` puts them in place. The cube's default
# ones (docs/idea.txt) until a project says otherwise.
FACE_COLORS = MappingProxyType({face: QColor(color) for face, color in enumerate(CUBE_FACE_COLORS, start=1)})

# The open project's body: its faces are painted in FACE_COLORS, another body's in that body's own default colours.
_FACE_COLORS_BODY: Body = CUBE

# The grey squares of a template's face that has no colour yet (a chessboard with white).
UNCOLORED_FACE = QColor("#E6E6E6")

# Outline of the grid's preview square in the settings.
SWATCH_OUTLINE = QColor("#000000")

# Second colour of the hatch pattern and of dashes of cuts inside a face.
WHITE = QColor("#FFFFFF")

# A template's loop, and its fold lines (dashed).
TEMPLATE_LOOP = QColor("#3C4043")
TEMPLATE_FOLD = QColor("#5F6368")

# Thin outline of vertex circles, so that sectors stand out on similar colours.
VERTEX_OUTLINE = QColor("#3C4043")

# Debug vertex labels.
LABEL = QColor("#000000")

# Ruler lines and points (red, so they stand out on every face colour and never look like the black error flashes).
RULER = QColor("#C5221F")

# Text of ruler labels, drawn on a translucent white box so it's readable over the hatch.
RULER_TEXT = QColor("#000000")
RULER_LABEL_BACKGROUND = QColor(255, 255, 255, 210)

# The instrument panel's buttons: raised (lit from above), a little darker under the mouse, pushed in while pressed or
# switched on (the Ruler, the Bounds).
TOOL_BUTTON_TOP = QColor("#FFFFFF")
TOOL_BUTTON_BOTTOM = QColor("#E3E6EA")
TOOL_BUTTON_BORDER = QColor("#A9AEB5")
TOOL_BUTTON_HOVER_BOTTOM = QColor("#D6DAE0")
TOOL_BUTTON_HOVER_BORDER = QColor("#7C828A")
TOOL_BUTTON_DOWN_TOP = QColor("#C6CBD2")
TOOL_BUTTON_DOWN_BOTTOM = QColor("#E0E3E7")
TOOL_BUTTON_DOWN_BORDER = QColor("#5F6368")

# The outline of the colour squares that name faces in validation's messages (a white face shows too).
COLOR_SQUARE_OUTLINE = QColor("#404040")

# The Validate button of a template that's Valid: a muted green, raised like the other buttons.
VALID_BUTTON_TOP = QColor("#E3F2E1")
VALID_BUTTON_BOTTOM = QColor("#BFDDB9")

# The Validate button of a template that's Invalid: a muted red; a little darker under the mouse, and pushed in.
INVALID_BUTTON_TOP = QColor("#F7E1E0")
INVALID_BUTTON_BOTTOM = QColor("#E4B9B6")
INVALID_BUTTON_HOVER_BOTTOM = QColor("#D9A6A2")
INVALID_BUTTON_DOWN_TOP = QColor("#D9A6A2")

# The status bar's word on the project: unsaved changes (it should catch the eye), or all saved (quiet).
UNSAVED = QColor("#E37400")
SAVED = QColor("#5F6368")

# The bounding rectangle (thin line).
BOUNDING_RECTANGLE = QColor("#000000")

# Success: the bounding rectangle's area is below the threshold. Clearly different from face 3's green (#008A4B).
SUCCESS = QColor("#39D353")

# The Bounds button green on success, while it's switched on: pushed in (darker from the top, as TOOL_BUTTON_DOWN_*,
# with TOOL_BUTTON_DOWN_BORDER), so that it's told apart from the switched-off one. The area's text is in the top one.
SUCCESS_DOWN_TOP = QColor("#1F9A35")
SUCCESS_DOWN_BOTTOM = QColor("#30BC48")

# The new cut line being drawn: a translucent halo around its dashes and points, so it differs from existing cuts.
CUT_LINE_HALO = QColor(255, 214, 0, 170)

# The segment from the cut line's last point to the mouse.
RUBBER_BAND = QColor(32, 33, 36, 200)

# The cut line where it's off the net (outside it, or in a hole: it cuts nothing there), and its points there.
CUT_LINE_OFF_NET = QColor("#8C8C8C")

# A rejected segment is shown in this colour for a moment (docs/idea.txt: black for 200 ms).
REJECTED = QColor("#000000")

# Ring around a perimeter vertex under the mouse (a click there starts / ends the cut line at that vertex).
VERTEX_HIGHLIGHT = QColor(255, 214, 0, 230)

# Translucent box behind debug labels, so they're readable on the hatch too.
LABEL_BACKGROUND = QColor(255, 255, 255, 200)

# Text that says what's wrong (in a window: why a typed point can't be placed).
ERROR_TEXT = QColor("#C5221F")

# The coordinates hint (a point's exact coordinates, next to the mouse): its translucent box, its border and its text.
COORDINATES_BACKGROUND = QColor(255, 255, 255, 190)
COORDINATES_BORDER = QColor(95, 99, 104, 160)
COORDINATES_TEXT = QColor("#202124")

# Points the cut line gets automatically (crossings with cube edges): plain grey while the line is being drawn
# and edited, so they're not mistaken for points the user placed (and can drag or delete).
DERIVED_POINT = QColor("#9E9E9E")

# Counterpart images of the cut line's endpoints (docs/idea.txt: z_3): small black dots while the line is being drawn
# and edited (they can't be edited themselves; they follow their endpoint).
COUNTERPART_IMAGE = QColor("#000000")

# The guiding line (thin, straight across the sheet; and the segment to the mouse while it's being made), and the
# dots where it crosses cuts and fold lines (as the counterpart images).
GUIDE_LINE = QColor("#000000")
GUIDE_DOT = QColor("#000000")

# A part of a cut that can't be chosen for gluing: thin and black while the user hovers the perimeter in CUT_EDITING.
USELESS_CUT = QColor("#000000")

# The circle in the middle of a cut-line segment while the mouse button is down on it.
PRESSED_MIDPOINT = QColor("#000000")

# The round "approve" button: its inside, and its colour while the rearrangement can't be approved (when it can, it's
# SUCCESS).
APPROVE_BUTTON_FILL = QColor("#FFFFFF")

# The approve button is lit from above: its fill goes from APPROVE_BUTTON_FILL at the top to this at the bottom, and it
# casts a soft shadow.
APPROVE_BUTTON_SHADE = QColor("#D5D8DC")
APPROVE_BUTTON_SHADOW = QColor(0, 0, 0, 90)

# The approve button while it's pressed: pushed in, so the top of its inside is in shadow.
APPROVE_BUTTON_PRESSED_TOP = QColor("#9AA0A6")
APPROVE_BUTTON_DISABLED = QColor("#9E9E9E")


def set_face_colors(colors: Sequence[str], body: Body = CUBE) -> None:
    """Use these face colours ("#RRGGBB", face k: colors[k - 1]) for the faces of `body` (the open project's) from
    now on."""
    global FACE_COLORS, _FACE_COLORS_BODY
    FACE_COLORS = MappingProxyType({face: QColor(color) for face, color in enumerate(colors, start=1)})
    _FACE_COLORS_BODY = body


def face_colors_in_place() -> tuple[tuple[str, ...], Body]:
    """The face colours in place now ("#RRGGBB") and the body they're for (`set_face_colors`)."""
    return tuple(color.name().upper() for color in FACE_COLORS.values()), _FACE_COLORS_BODY


def face_color(body: Body, face: int) -> QColor:
    """The colour face `face` of `body` is painted in."""
    if body is _FACE_COLORS_BODY:
        return FACE_COLORS[face]
    return QColor(body.colors[face - 1])


def set_grid_color(grid: QColor) -> None:
    """Use this grid colour from now on."""
    global GRID
    GRID = grid
