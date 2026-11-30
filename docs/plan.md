# Cube Net: implementation roadmap

This roadmap is based on [`idea.txt`](idea.txt), the specification and the source of truth for behaviour.
This file describes **how** and **in what order** to build it. If the two disagree, `idea.txt` wins and this file
gets fixed.

---

## 1. Guiding principles

1. **Keep the core separate from the UI.** All geometry, topology, cutting, gluing, validity checks, history and
   serialization live in a pure-Python package (`cube_net.core`) that never imports Qt. The Qt layer (`cube_net.ui`)
   only draws the state and turns mouse/keyboard input into core calls. The hard part of the project is the core, and
   that's what makes it testable without a GUI.
2. **Use exact arithmetic everywhere in the core.** Coordinates are `fractions.Fraction`. Every rearrangement is a
   rotation by k·90° plus a translation, so coordinates stay rational forever. Tests like "touches", "is collinear" and
   "lies on the perimeter" then need no tolerance. Floats are used only for drawing (and for the bounding-rectangle
   *display*, though see §4.7: even its area is rational).
   Points the application works out (where a cut line crosses a cut or a fold, Shift's and a locked slope's points,
   a rearranged net) are exact too, never rounded; only mouse clicks are (see 3). Their numbers grow with the
   generations of cuts, so an action that would make a numerator or a denominator longer than `MAX_NUMBER_DIGITS`
   (2100) digits is refused, telling which point it is (`geometry/long_numbers.py`, `cutting/too_long.py`,
   `template/too_long.py`, `ui/too_long_message.py`). 2100 keeps every number well below the 4300 digits Python turns
   into text by default, so saving never fails.
3. **One entry point for user input.** Every point that comes from the mouse goes through one `quantize()` function
   (sheet floats → `Fraction`). For now it rounds each coordinate to 1/1000 unit, which keeps fractions small and
   readable. Snapping will go there later without touching anything else.
4. **A serializable, snapshot-friendly state.** The whole editor state (net, cut line in progress, state machine state)
   can be turned into plain data (dicts/lists) and restored exactly. Undo/redo and save/load are built on that.
5. **Invariants are checked in code.** A `validate_net()` function asserts every structural invariant (§3.4). Tests
   call it after every operation, and debug builds call it after every action.
6. **Test-first for the core.** pytest for unit and scenario tests, hypothesis for property tests (random valid cuts
   must keep every invariant), pytest-qt with `QT_QPA_PLATFORM=offscreen` for UI smoke tests.
7. **See it early.** Logic and its UI are built together, in small steps, so every feature can be tried in the
   app as soon as possible (§7).
8. **Small modules.** Only very close relatives share a source file: a class and its tiny helpers. Anything else gets
   its own module. When an area grows to several modules, it becomes a package, like `core/geometry/`. Tests mirror
   the source layout (`tests/core/geometry/test_vec.py` tests `core/geometry/vec.py`).

---

## 2. Tech stack and project setup

| Item          | Choice                                                                          |
|---------------|---------------------------------------------------------------------------------|
| Python        | 3.14.10 (venv `cube_net_3.14.10`)                                               |
| GUI           | PyQt6 6.12 (`QGraphicsView`-based sheet)                                        |
| Tests         | pytest, pytest-qt, hypothesis                                                   |
| Lint / format | ruff (lint + format), mypy in non-strict mode for `core`                        |
| Packaging     | `pyproject.toml` (setuptools); PyInstaller → `.deb` / AppImage later (§7, M11)  |
| App settings  | `QSettings` (face colours, last project path, recent projects)                  |
| Project file  | single file `*.cubenet`: gzip-compressed JSON with a `format_version` field     |

**Dependencies** are declared only in `pyproject.toml`; there is no `requirements.txt`:
- runtime dependencies go in `[project] dependencies` (PyQt6);
- dev tools go in `[project.optional-dependencies] dev` (pytest, pytest-qt, hypothesis, ruff, mypy).

Install or update everything in the venv with `pip install -e ".[dev]"`, run from the project root. The `-e`
(editable) install also makes `cube_net` importable from `src/`, so `python main.py` works from the IDE.

Dropped from the old `requirements.txt`:
- numpy and shapely: they work in floats, and we need exact predicates.
- pyyaml and python-json-logger: we use JSON and the standard `logging` module.

**Layout:**

```
cube_net/
├── pyproject.toml
├── main.py                      # thin launcher: from cube_net.app import main
├── docs/
│   ├── idea.txt
│   └── plan.md
├── src/cube_net/
│   ├── app.py                   # QApplication bootstrap, startup logic
│   ├── core/
│   │   ├── geometry/            # one module per closely related group of definitions
│   │   │   ├── vec.py           # Vec, to_fraction
│   │   │   ├── rigid90.py       # Rigid90: rotation k*90° + translation, compose/invert
│   │   │   ├── predicates.py    # orient, segment classification
│   │   │   └── quantize.py      # quantize(): UI floats -> Fraction (1/1000 for now)
│   │   ├── cube/
│   │   │   ├── topology.py      # CubeTopology: faces, vertices, edges, frame transitions
│   │   │   └── surface_point.py # SurfacePoint: canonical point on the cube surface
│   │   ├── net/
│   │   │   ├── elements.py      # NetVertex, HalfEdge, Region, EdgeKind (the DCEL building blocks)
│   │   │   ├── net.py           # Net: queries (regions, perimeter, folds, cuts, counterparts, images)
│   │   │   ├── builder.py       # build_net() from region polygons, with input checks
│   │   │   └── default_net.py   # default_net(): the cross
│   │   ├── invariants.py        # validate_net()
│   │   ├── cutline.py           # cut line in progress + validation rules
│   │   ├── split.py             # inserting the cut line into the net, halves
│   │   ├── rearrange.py         # gluing transform, overlap check, approve + auto-glue
│   │   ├── cleanup.py           # removal of redundant points
│   │   ├── bounding.py          # convex hull + minimum-area rectangle
│   │   ├── editor.py            # state machine (DEFAULT/CUTTING/CUT_EDITING/CUT_APPROVING)
│   │   ├── history.py           # undo/redo deque + redo stack with special rules
│   │   └── project/             # project = editor state + settings + history + point names; file format
│   └── ui/
│       ├── main_window.py       # menus, instrument panel, status bar
│       ├── sheet_view.py        # QGraphicsView: zoom, pan, scrollbars, coordinate mapping
│       ├── items/               # QGraphicsItems: sheet+grid, net, cut line, overlays
│       ├── painter/             # hatching, dashed edges, vertex circles, styles
│       ├── controllers/         # input handling per state; ruler tool
│       ├── settings_panel/      # the settings panel (Preferences, Style)
│       ├── style/               # the user's style, applied to net_style and palette
│       └── palette.py           # face colours, highlight variants, UI colours
└── tests/
    ├── core/ ...
    └── ui/ ...
```

---

## 3. Core data model

### 3.1 Numbers and geometry (`geometry/` package)
- `Vec(x: Fraction, y: Fraction)`, immutable and hashable.
- `orient(a, b, c) -> -1 | 0 | 1`, computed exactly.
- `classify_segments(p1, p2, q1, q2)` returns a `SegmentIntersection`: `DISJOINT`, `CROSSING` (one point strictly
  inside both), `TOUCH` (one common point that is an endpoint of at least one segment: shared endpoint, T-shape,
  collinear end-to-end) or `OVERLAP` (a common sub-segment of positive length). Every validity rule is built on this
  one function, so it gets the most thorough tests. `orient` doesn't tell 0° from 180°; `classify_segments` does.
- `quantize(x, y)`: UI floats → exact `Vec` rounded to 1/1000 unit (`QUANTUM`).
- `Rigid90(k, t)`: maps `p ↦ R^k·p + t`. It can compose, invert, act on points and segments, and be serialized.
  `Rigid90.from_segments(src, dst)` finds the transform that sends segment `src` onto `dst` with matching endpoints. It
  asserts that the rotation is a multiple of 90°; that assertion doubles as an invariant check.

### 3.2 Cube surface (`cube/` package)
- Six faces, numbered 1–6 as in `idea.txt`. Each face has a local frame `(u, v) ∈ [0,1]²`, chosen so that in the
  default net every face's placement is a pure translation. Example: face 2 local (0,0) ↦ sheet (11,12).
- **`CubeTopology`** (`cube/topology.py`, instance `CUBE`): the only hand-written data is the default net itself:
  the vertex labels at each face's 4 corners, plus each face's sheet origin in the default net. Everything else is
  derived and self-checked: vertex → 3 faces, 12 edges → 2 faces each, adjacency, opposite faces, and
  `transition(f, g)`, the `Rigid90` that unfolds face `f` across the shared edge into `g`'s frame. Labels A..H are
  internal ids; they're never shown to the user.
- **`SurfacePoint`** (`cube/surface_point.py`): a point on the cube surface in **canonical form**: `(face, local)`
  in the frame of the lowest-numbered face that contains it. It can be created from any containing face, and it
  also carries the derived `faces` (1, 2 or 3), `vertex` label (for cube vertices) and `edge` (for points inside an
  edge). `local_in(face)` gives its coordinates in any other containing face.

  Two `SurfacePoint`s are equal exactly when they are the same point of the cube. This is what makes "counterparts"
  and "matching" in `idea.txt` well-defined: a perimeter segment is identified by its pair of `SurfacePoint`s.
- `faces(p)` returns the face set (1, 2 or 3 faces). This drives vertex colours. A segment's colours are the
  *intersection* of its endpoints' face sets: 2 faces means a cube edge, 1 face means face colour plus white.

### 3.3 Net (`net/` package): a DCEL over the sheet plane
- **Vertex** (an *image*): its sheet position (`Vec`) and its `SurfacePoint`. Several vertices can share one
  `SurfacePoint`, like A_1, A_2 and A_3.
- **Half-edge**: origin vertex, twin, next, prev, region, and a `kind`:
  - `FOLD`: a cube edge inside the net, always drawn;
  - `SEAM`: an inner glued user cut, never drawn;
  - `BOUNDARY`: a perimeter cut.

  Every edge has two half-edges; a boundary edge's outer half-edge has `region = None`, and the outer half-edges form
  the perimeter cycle (clockwise). A cut's **counterpart** is found by its `SurfacePoint` pair (reversed).
- **Region**: a polygon that lies in exactly one cube face. It stores the face id and a `Rigid90` placement
  (face-local → sheet), which the hatching and colour code use. Regions can be non-convex.
- **Perimeter**: the single boundary cycle of half-edges. Touching parts of the net mean the same sheet position can
  appear more than once in the cycle; that's allowed.
- Lookup indices: `SurfacePoint → [vertex images]` and `(SurfacePoint, SurfacePoint) → [boundary half-edges]`.
  They're rebuilt after each structural operation, which is cheap at this size.
- `default_net()` builds the cross with 6 regions, 5 fold edges, 14 boundary segments and 14 boundary vertices,
  using the coordinates from `idea.txt`.

### 3.4 Invariants (`invariants.py`)

`validate_net(net)` checks:
1. The DCEL is consistent: next/prev/twin are mutual, and every cycle closes.
2. The total area of all regions is exactly 6.
3. Every region's vertices share exactly one common face, and it equals the region's face id.
4. Each boundary segment has **exactly one** counterpart, which is a different boundary half-edge.
5. Counterparts have **identical subdivisions**: every split point on one exists on the other.
6. Every cube vertex appears only on the perimeter.
7. No region interiors overlap (§4.5); touching is allowed.
8. Every region's placement is consistent with its vertices' local coordinates (`placement(local) == position`).
9. In DEFAULT state: no `SEAM` edges, no inner vertices and no redundant perimeter points (§4.6).

---

## 4. Core algorithms

### 4.1 Hit-testing and nearest-point (core, in sheet units)
- `nearest_boundary_segment(p, max_dist, side="inside")`: the "hitbox inside the face" rule. A boundary segment is a
  hit only if `p` lies on the region's side of it within `max_dist`. `max_dist` comes from the UI and is converted
  from pixels to units. When two parts touch, each side reaches only its own segment.
- `project_onto_segment(p, seg)` gives the closest point, clamped to the closed segment (endpoints included).
- `point_in_net(p)`: point location in regions.

### 4.2 The cut line in progress (`cutline.py`)
- Data: an ordered list of 2 to 51 points. The first and last points are attached to a boundary half-edge and a
  parameter along it; inner points are free sheet positions. The data also includes the counterpart images
  inserted for each endpoint (the z_3 rule).
- Validation functions return either OK or the offending segments, so the UI knows what to flash black:
  - `can_add_point(p)`: the new segment last→p is strictly inside the net. It doesn't touch the perimeter except
    at p, when p is an endpoint on the boundary, and it doesn't touch the other cut-line segments except at the
    shared endpoint. A collinear back-track counts as a violation.
  - `can_delete_point(i)`: the segment P(i-1)→P(i+1) follows the same rule.
  - `can_move_point(i, p)`: same rule for the 1 or 2 moved segments.
  - Endpoint rules: the two endpoints can't be the same net point. They *may* be two images of one `SurfacePoint`.
    A direct first segment along the start's own boundary segment is rejected.
- Counterpart image insertion: an endpoint at `SurfacePoint s` on boundary segment `X_i–Y_j` inserts a vertex for
  `s` into the counterpart `X_k–Y_m` right away. Moving the endpoint moves that image too; removing the endpoint
  removes it.

### 4.3 Splitting the net along the cut line (`split.py`)
- Insert the cut line into the DCEL. Break each cut-line segment at every crossing with a `FOLD` edge (the same points `crossings()` already shows while drawing) (a cube edge),
  so each piece lies in a single region (`idea.txt` note 3). There are no inner vertices or seams in DEFAULT state
  (§4.6), so a fold crossing is the only kind of break. New crossing
  points get `SurfacePoint`s computed from the region placement.
- The new edges become two boundary half-edges (one per side) that coincide geometrically. They're counterparts.
- Compute the **two halves** with a flood fill over regions that doesn't cross the cut line.
- This happens when entering CUT_APPROVING. While editing, the cut line is an overlay and the net is untouched,
  apart from the endpoint counterpart images.

### 4.4 Rearrangement (`rearrange.py`)
- Clicked boundary segment `S` in half H1; its counterpart `S'`:
  - if `S'` is in H1, reject (flash black);
  - if the click is on the cut line itself, ignore it.
- `T = Rigid90.from_segments(S', S)` with matching `SurfacePoint`s. Apply `T` to every vertex of the half that
  contains `S'`, and compose `T` into those regions' placements.
- The result is a *candidate* net. It is **not glued yet**: `S` and `S'` coincide but stay separate boundary
  half-edges until approval. Store the candidate together with which segment pair is meant to be glued.

### 4.5 Overlap check: what "self-intersection" means (`cutting/overlap.py`)
The criterion: the interiors of the two halves must not share any area; touching is allowed. Each half is free of
overlaps by itself, so only pairs of perimeter segments from different halves are compared (O(n²), fine at this size):
1. **Proper crossings** are a violation; both segments are marked.
2. **Contacts** are every touching point, and the middle of every collinear overlap. At each one, compare the angular
   sectors each half occupies around that point (`geometry/sectors.py`, exact). A shared positive angle is a violation;
   the segments bounding those sectors are marked. This one rule covers collinear segments with the net on the same or
   on opposite sides, a vertex poking through a segment, touching at a point, and reflex corners.
3. One half can't lie inside the other without a contact, because the halves share the glued cut.

Output: the set of cuts to draw in black (empty: valid). Tests compare the verdict with the exact shared area
(`tests/core/cutting/net_checks.py`); at a larger scale, 2008 random rearrangements agreed.

### 4.6 Approval: glue, auto-glue, cleanup (`cutting/approve.py`)
1. Glue `S` with `S'`: merge their endpoint vertices and make the pair twins with kind `SEAM`, or `FOLD` if the
   segment lies on a cube edge.
2. **Auto-glue** (`idea.txt` note 5): from each end of `S`, walk along the perimeter on both sides in step. The next
   pair is glued while it is made of the same two `SurfacePoint`s *and* now coincides point-by-point. Stop at the
   first pair that fails.
3. **Cleanup** (note 6):
   - Dissolve every `SEAM`: an inner glued user cut carries no information. That merges the two regions of the same
     face it separated.
   - Remove every vertex that is now inside the net: it's never a cube vertex (§3.4 item 6). If it lies on a cube
     edge, the two `FOLD` pieces it separated are merged into one.
   - Remove perimeter points that aren't cube vertices or branching points, where every image has the perimeter
     passing straight through and both adjacent cuts have the same colours. Merge those adjacent cuts in *all*
     images.
   - So the net in DEFAULT state never has inner `SEAM` edges or inner vertices. `SEAM` exists only transiently.
4. Run `validate_net()`.

### 4.7 Bounding rectangle (`bounding.py`)
- Exact convex hull (Andrew's monotone chain) over all boundary vertex positions.
- For each hull edge `e = (dx, dy)`, the area of the edge-aligned rectangle is
  `(max·e − min·e) · (max e×p − min e×p) / |e|²`. This is **rational**, so the minimum area is exact and the
  `< threshold` comparison is exact too. Rectangle corners are only needed as floats, for drawing.
- It works on any candidate net, including invalid ones.
- Test values: the default cross gives 12, and other known hexomino nets give known areas.

### 4.8 Sheet bounds
The bounding box of the net plus 5 units on each side, recomputed whenever the net changes, including while in
CUT_APPROVING.

---

## 5. Editor state machine and history

### 5.1 `Editor` (`editor.py`)

| State         | Data                                            | Allowed user actions                                        |
|---------------|-------------------------------------------------|-------------------------------------------------------------|
| DEFAULT       | net                                             | click a boundary segment → #1 (first point) → CUTTING      |
| CUTTING       | net, cut line (open)                            | click inside → #1; click on boundary → #1 → CUT_EDITING    |
| CUT_EDITING   | net, cut line (closed), endpoint images         | midpoint circle → #1; Ctrl+click → #2; drag → #3; click a boundary segment → #4 → CUT_APPROVING |
| CUT_APPROVING | candidate net, glue pair, validity result       | Ctrl+Enter / ✓ (only if valid) → #5 → DEFAULT             |

Undo and redo are available in every state. Each public method either performs one action, or returns a
`Rejection` describing what to flash (segments, and the 200 ms "black" hint). The editor never touches Qt.

### 5.2 History (`history.py`)
- `History` holds `done: deque[HistoryEntry]` with `maxlen=1000`, plus `undone: list[HistoryEntry]`. It knows nothing
  about the editor: an entry is `(kind, before, after, forget_on_undo)`, and `before`/`after` are whatever its owner
  uses as a state.
- `Editor` records an `EditorSnapshot` (net, cut-line points, rearranged candidate, number of approved cuts) before and
  after each action. Nets and candidates are never changed once they're made, so snapshots share them and an entry
  costs next to nothing. Undo gives back exactly the same objects.
- What changes nothing isn't an action: rejected actions, ignored clicks, and a point released where it was.
- A point being dragged blocks undo and redo until the mouse is released.
- M9 writes these snapshots to the project; shared nets should be written once.
- Rules from `idea.txt`:
  - a new action clears `undone`;
  - undoing #5 also undoes the #4 before it, if that #4 is still in `done`;
  - redo always redoes **exactly one** entry;
  - undoing a #4 that produced an invalid candidate drops it, so it isn't pushed to `undone`;
  - the redo stack is saved into the project.
- Tests: table-driven scenarios, including trimming at 1000 entries when the oldest entry is a #5 or a #4.

### 5.3 Project (`project.py`)
- `Project = {state, history, settings, labels}`. The file (`.cubenet`) is gzipped JSON: `{format_version, settings:
  {area_threshold: "7.100"}, labels, nets, rearranged, states, state, history}`.
- Nets, rearrangements and states are stored once, in tables, and referred to by index. That keeps the file small, and
  what was shared stays shared after loading. Element ids and order are kept, numbers are exact strings ("1/3").
- Every state has its `origin` (`core/origin.py`: where the shown coordinates start, the point it was moved by and
  that point's name; right click -> Move the origin), so moving it is an action (`MOVE_ORIGIN`) undone, redone and
  saved like the others. Format version 2 added it; version 1 files still load (with the default origin).
- Every state also has the guiding line (`core/guide.py`: `guide_start` while it's being made, `guide` once it is;
  right click -> Guiding line), so making it is two actions (`START_GUIDE`, `FINISH_GUIDE`). Format version 4 added
  them (agreed with the user on 2026-11-30: older versions of the app can't open such files); older files load without.
- The ruler and the view (zoom, position) aren't part of a project.
- The threshold is stored as a decimal string, validated as positive, at most 3 decimals and at most 12.000.
- Saving writes to a temp file, then renames it, so a crash can't corrupt the project.
- Loading validates the version and structure and runs `validate_net`. Any failure is reported to the user
  (startup flow, §6.6).

---

## 6. UI layer

### 6.1 Main window
- **Menu:**
  - File: New (Ctrl+N), Open… (Ctrl+O), Save (Ctrl+S), Save As… (Ctrl+Shift+S), Quit (Ctrl+Q);
  - Edit: Approve cut (Ctrl+Enter), Undo (Ctrl+Z), Redo (Ctrl+Y);
  - Help (after View): About (name, version 1.0, build, credits with a link to the puzzle; Escape closes it),
    Help (F1: `ui/help/help_window.py`), Check for updates (`ui/updates/`, the rules in `core/version.py` and `core/update_policy.py`; download and
    install: `package_download.py`, `installation.py`, and per system `windows_update.py`, `appimage_update.py`,
    `macos_update.py`; tried without a release by `scripts/make_test_release.py` and `$CUBE_NET_UPDATES_URL`);
  - View: Instruments and Settings, each with a check box on the right that shows whether it's shown
    (`ui/check_on_right_style.py`; a click on the item switches it; both remembered in `AppSettings`). Instruments
    shows or hides the instrument panel (it has no right-click menu); Settings shows or hides the settings panel (`ui/settings_panel/`), over the right side of the sheet, at most a
    third of the screen wide. Tabs: Preferences (vertex labels, session logs, blinking on success, maximum zoom) and Style (face colours,
    tiling, dashes and their thickness, vertex radius, grid colour and thickness; each section restores its defaults
    after a confirmation). App settings in `AppSettings`; changes apply at once.
- **Instrument panel:**
  - Ruler toggle;
  - the area label (3 decimals), the project's target area (an input, 0 to 20, 3 decimals), the bounding-rectangle
    toggle;
- **Languages** (`ui/i18n/`): English and Russian. Every text the user sees goes through `tr("English text")`, or
  `bind(widget, setter, "English text")`, which sets it again when the language changes (switching is live). Russian
  texts are in `russian.py`; a test scans the source and fails for any text without a translation. Qt's own texts come
  from its `qtbase_ru` translations. Project-file errors are templates with values (`ProjectFileError`), so the core
  stays without Qt and the window translates them (`error_text`).
- **Number fields** ignore the mouse wheel (`ignore_wheel`, applied to every one of the main window): scrolling over
  one passes the wheel on to what's behind it.
- **Style:** the defaults are in `net_style.py` and `palette.py`; `ui/style/` holds the user's `Style`, and
  `apply_style` puts it into those modules, which everything reads when it paints or hit-tests.
- **Vertex labels and session logs** (Settings → Preferences) are app settings (`AppSettings`, stored with `QSettings`).
  The feature stays in the app for good (it's how vertices on the same face are told apart);
  `DEFAULT_SHOW_VERTEX_LABELS` is True, in releases too (decided against switching it off for them).
- **Status bar:** mouse coordinates in sheet units with 3 decimals, plus the current state name. The state name helps while
  developing and may stay.

### 6.2 Sheet view (`sheet_view.py`)
- A `QGraphicsView` with scrollbars. Scene units are cube units with Y flipped (`scale(s, -s)`), so the core's
  coordinates are used as-is.
- **Zoom:**
  - mouse wheel, only while the cursor is over the sheet rectangle;
  - the point under the cursor stays fixed;
  - limits (`zoom.zoom_limits`): in, up to the app setting `max_zoom` (Settings → Preferences); out, until the shown
    net takes `MIN_ZOOM_NET_SCREEN_FRACTION` (50%) of the screen, never beyond the zoom-in limit. When the net or the
    setting changes, the zoom is brought within the limits around the middle of the view.
- **Initial zoom:** the default net (4 units tall) takes 50% of the *screen* height, using the screen the window is
  on.
- **Pan:**
  - left-drag from wherever the click means nothing else, even inside the net: `CutTool.claims` decides, per state
    (never while the ruler is active);
  - scrollbars.
- When the sheet bounds change, the net stays at the same screen position: the view is adjusted, not the net.

### 6.3 Items and painting
A few custom items with hand-written `paint()` methods, not thousands of small items:
- `SheetItem`: white background and the light-grey 1×1 grid.
- `NetItem`, painted bottom to top:
  1. Hatch fill, per region: clip to the region polygon, apply the region placement, then draw the 10×5 cells, each
     split into a white lower triangle and a coloured upper triangle in face-local coordinates. Cache one
     `QPainterPath` per face pattern. The fill hides the grid.
  2. `FOLD` edges: two-colour dashes, centred on the line.
  3. Boundary cuts: dashes drawn **inside** the region, offset inward by half the line width. Dash length is 1/20
     unit, with the phase anchored to the position along the cube segment, so both counterparts look identical.
     Colours: 2 faces, or face colour plus white.
  4. Vertex circles, centred on the true position, with equal sectors for now (1, 2 or 3 colours).
- `CutLineItem`: the cut line in progress, in "highlighted" colour variants. It shows hollow midpoint circles in
  CUT_EDITING and the rubber-band segment in CUTTING (hidden while the ruler is active).
- `OverlayItem`:
  - hover highlight;
  - black flashes (a `QTimer`, 200 ms);
  - the segment chosen for gluing in CUT_APPROVING;
  - black overlap segments;
  - the bounding rectangle: thin black, or green under the threshold.
- `RulerItem`: points, lines, coordinate labels and distance labels, all with 3 decimals.
- Ruler with SHIFT (M10): the first segment goes horizontal or vertical; every next one parallel or perpendicular to
  the previous segment, whichever is closer to the mouse (`restricted_point`). The point lands on a grid of at most
  1/1000 along that direction, and the direction is reduced to the smallest integer vector, so coordinates stay small
  however long a restricted ruler gets.
- Line widths, hitbox widths and circle radii are in **pixels**, constant on screen at any zoom, as decided. They're
  converted to units for hit-testing at the current zoom. If the user zooms far out, lines can be wider than faces;
  that's accepted.

### 6.4 Controllers (`controllers/`)
- One controller per editor state, which translates Qt events into editor calls. Precedence:
  1. ruler active → ruler;
  2. otherwise the state controller;
  3. otherwise, wherever the click means nothing in that state, panning.
- Hover: the nearest boundary segment within the inside-hitbox is highlighted, in DEFAULT, CUTTING (when about to
  end) and CUT_EDITING.
- Dragging cut-line points shows the live position; the result is validated on release (§4.2).
- SHIFT restricts the segment being made, or the one from the previous point to the dragged point, to horizontal or
  vertical (`core/cutting/straight.py`). `SheetView` tracks SHIFT, from the keyboard and from mouse events, so that it
  acts at once. Shift+press on an inner point starts a move (it never deletes; Ctrl+click does).
- SHIFT and CTRL are tracked whichever widget has the keyboard focus (an app-wide event filter; read anew when
  the window becomes active again). While the mouse is over the sheet they're also read every 50 ms: the desktop
  may take a key for itself (GNOME's "Locate pointer" grabs the left CTRL on X11), and then no key events come.
- CTRL is tracked like SHIFT (`ctrl_changed`): over an inner point it shows the red x, and Ctrl+press on one arms
  it like a button (no drag); released on the same point, it's deleted (the usual check and black flash).

### 6.4a Help -> Help animations (`ui/help/demo/`)
- No video files: an animation is a script of mouse input in sheet coordinates (`steps.py`: move, press, release,
  modifier keys, wait), in `scenes.py`. `DemoSheet` plays it on its own `SheetView` + `Workspace` (the same wiring as
  the main window's sheet, `ui/sheet/workspace.py`) by sending real mouse events, so the real editor and tools react,
  in the current style. The user's own mouse and keyboard are filtered out there (`SheetView(follow_keyboard=False)`).
- The pointer is drawn (`pointer.py`) with the app's cursors, a ring on each click and a "Ctrl" key cap while CTRL is
  held. The view shows a fixed box (`SheetView.show_fixed`), whatever the zoom limits.
- An animation that starts where others end runs their scripts at once first (`DemoPlayer(before=...)`); a replay
  starts on a fresh sheet.
- The vertex labels follow the app setting (`Workspace.show_labels`, the same as the main window's), with names of
  their own for the new points. The wheel isn't the sheet's there (a fixed view leaves it alone), so the page scrolls.
- The text between two animations is one `TextBlock` (a read-only `QTextBrowser` as tall as its text), so it can be
  selected across paragraphs; the step numbers are pictures it draws itself.

### 6.5 Blinking and colours (`palette.py`)
- Face colours come from `QSettings`, with the defaults from `idea.txt`. Each colour also has a derived
  "highlighted" variant.
- The bounding-rectangle button blinks at 6 changes per second (a 167 ms `QTimer`) while area < threshold. The area
  label and the rectangle turn green.
- The "success" green is a separate palette entry that must be clearly different from face 3's #008A4B. Start with
  a bright lime such as #39D353 and tune it in M4 by looking at it next to face 3.

### 6.6 Startup and files
- The window starts with nothing open (`MainWindow(empty=True)`, `show_nothing`): the grey `EmptyArea` instead of the
  sheet, the instruments and Settings -> Style off, nothing to save or undo. Then it reopens the project the user worked
  on last, kept in `QSettings` (saving or opening a project sets it):
  - nothing there (the first start): File -> New's window; given up, nothing stays open;
  - loading fails: show why (over the grey area), and offer a new project (File -> New's window) or Open…. It's
    forgotten then, so that it isn't asked about at every start.
- New/Open/Quit when there are unsaved changes: ask "Save changes?" with Save / Don't save / Cancel. A project has
  unsaved changes when the history's revision differs from the one it was saved at. Every action, undo and redo changes
  it: the history is saved too, so an undo back to the saved state still isn't what's in the file. Closing the window
  counts as Quit. Settings aren't part of the history (no undo), so a project also has unsaved changes while they differ
  from the saved ones. The title shows the file's name, and `*` while there are unsaved changes.

---

### 6.7 Session recording (`ui/session/`)
- Purpose: reproduce exactly what the user did when they report a problem. One file per launch,
  `session-<date>-<time>-<pid>.log` in the app data folder (on Linux `~/.local/share/cube_net/Cube Net/sessions/`).
  Run from source (not a packaged build), the application is called "Cube Net (dev)": its settings
  (`~/.config/cube_net/Cube Net (dev).conf`) and logs (`~/.local/share/cube_net/Cube Net (dev)/sessions/`) are its own,
  so it never touches the installed application's (its last project above all).
  The path is printed to stderr and shown in the status bar at start.
- `SessionRecorder` is an application-wide event filter. It never consumes events, and the line format is described
  in its module docstring: positions over the sheet in sheet coordinates (3 decimals = the input rounding), other
  widgets by class and text.
- Keys that trigger a menu/toolbar shortcut arrive as `shortcut <key>` (Qt sends no plain key press then). The ruler
  writes `ruler on|off` and `ruler <x>,<y>` for every point.
- **Rule for new features:** when a feature changes the model (adds a cut point, glues, undoes, saves, ...), it also
  records one compact `note()` line, so a log shows both the input and its effect.
- The **Logs** button at the bottom of the instrument panel opens the folder in the system's file manager.
- App setting `record_session` ("Auto-start logging" in Settings → Preferences): logging starts by itself at launch.
  Off by default (`DEFAULT_RECORD_SESSION`). Switching it changes only the next start.
- **Start and stop** with the button above **Logs** on the instrument panel (a red dot: start; a red square in a
  frame: stop). At launch the file's header says `recording started: at app launch`; started with the button, a new
  file starts with `recording started: turned on by the user`. Either way it's followed by `state …` lines describing
  the current state (`MainWindow._record_state`), so the file alone is enough to reproduce what follows. Stopping
  writes `stop turned off by the user` and closes the file; starting again starts a new file.
- **The state snapshot.** `state snapshot <base64>` holds the whole project, unsaved work included: the bytes of a project
  file. It's written whenever recording starts and whenever another project comes along; with nothing open (at launch)
  there's none, so the log's first snapshot is the reopened project (or the one started instead).
  `python -m cube_net.ui.session.snapshots <log>` turns snapshots back into `.cubenet` files next to the log, ready for
  File → Open. The other `state …` lines are what a project doesn't hold (labels setting, window size, bounds, ruler,
  view), plus a short summary for a person to read.
- **Keep it complete.** Whatever goes into a project gets into the snapshot by itself. Any new state outside a project
  must extend `_record_state`.

## 7. Milestones

**Vertical slices.** Every milestone delivers a feature end to end: core logic, its UI, and tests. Inside a
milestone, work goes one class/module at a time, and **as soon as some logic can be shown or used in the app, its UI
part is built right away**, before more logic is added. Every step marked 👁 ends with something you can try in
`python main.py`. Tests stay green after every step.

| #   | Milestone                         | Steps (👁 = you can try it in the app afterwards)                                                                                   | Done when |
|-----|-----------------------------------|-------------------------------------------------------------------------------------------------------------------------------------|-----------|
| M0  | Project setup                     | `pyproject.toml`, package layout, ruff, mypy, pytest/pytest-qt/hypothesis, thin `main.py`                                           | **Done.** |
| M1  | Geometry kernel                   | `Vec`, `orient`, `classify_segments`, `Rigid90`, `quantize`                                                                         | **Done.** |
| M2  | Sheet and the static default net  | 1. `CubeTopology`, `SurfacePoint` (**done**). 2. 👁 (**done**) Sheet view: white sheet with the 1×1 grid, Y-up coordinates (H_1 = (11,12)), mouse coordinates with 3 decimals in the status bar, initial zoom (net = 50% of screen height), mouse-wheel zoom around the cursor with the provisional limits, scrollbars, left-drag panning outside the net. The sheet bounds come from the 6 default face squares for now. 3. (**done**) Net model (DCEL) with `default_net()`: regions, fold edges, boundary segments, vertex images. 4. 👁 (**done**) Net painting: hatch per face, two-colour dashed fold edges and cuts (drawn inside the faces), vertex circles. 4a. 👁 (**done**) Development mode: debug labels (A_1, B_2, ..., then I, J, ..., Z, AA, ... for points created by cuts) next to all vertices; app setting, toggled in View → Show vertex labels, ON by default during development. 4b. (**done**) Session recording: a compact log of user input (clicks and drags in sheet coordinates, wheel, keys, menu items, zoom/scroll state, window size), one file per launch in the app data folder; app setting toggled in View, ON by default during development. Turning it on starts a new file that first describes the current state; turning it off ends the file. 5. 👁 (**done**) Hover highlight of cuts (hit-testing §4.1: hitbox 9 px inside the cut's face; the hovered cut is drawn 10 px wide). | The cross looks and behaves as specified |
| M3  | Ruler                             | **Done.** 1. Ruler model (points, segment lengths; no history). 2. 👁 Ruler toggle on the instrument panel (shortcut R), points, lines, coordinate and distance labels (kept inside the view), total length of the placed segments (Σ, under the button), panning disabled while active. | Behaviour as specified |
| M4  | Bounding rectangle                | **Done.** 1. `bounding.py` (exact hull + minimum-area rectangle). 2. 👁 Area label, toggle button, rectangle drawing, green colouring and blinking below the threshold (`ProjectSettings.area_threshold`, 7.100; editable in M9). Shortcut B. | 12.000 for the cross |
| M5  | Cut line                          | **Done.** 1. (**done**) Cut-line model and validation rules (§4.2). 2. 👁 (**done**) DEFAULT → CUTTING → CUT_EDITING in the app: start on a cut or a perimeter vertex (click inside its circle; a vertex wins over a cut), add points, rubber band, black flashes on rejection. 3. 👁 (**done**) Endpoint counterpart images (z_3), computed from the line (the net is only split when gluing, M6); projections onto a cut's end become that vertex; debug labels for the line's points and images (I_1, I_2, ...). Crossings of placed segments with cube edges are shown as vertices of the line right away; they are derived from the line (not draggable or deletable, they follow its points; drawn as small grey dots in CUTTING / CUT_EDITING, as normal vertices from CUT_APPROVING on; counterpart images of endpoints likewise, as small black dots), so every piece between two vertices lies in one face or along one cube edge. 4. 👁 (**done**) Midpoint circles, Ctrl+click delete (a rejection previews the line without the point, the shortcut black), dragging points checked on release (endpoints walk along the perimeter and snap to its vertices; inner points snap to fold lines and may not be released in a perimeter hitbox). Clicks in a fold line's hitbox land on the fold. Names of the line's new points are previews until the line is applied (M6). | Every CUTTING/CUT_EDITING rule from `idea.txt` is covered by core tests and usable in the app |
| M6  | Rearrange and the overlap check   | **Done.** 1. (**done**) Splitting the net along the cut line, the two halves (§4.3). 2. (**done**) Rearrangement (§4.4). 3. 👁 (**done**) Clicking a segment moves the other half (CUT_APPROVING), while hovering a perimeter edge in CUT_EDITING the parts that can't be chosen are thin and black, the glued segment is shown, a counterpart in the same half flashes black; the sheet and the bounding rectangle follow; Ctrl+Z goes back to CUT_EDITING (M8). 4. (**done**) Overlap check (§4.5), verified against the exact shared area. 5. 👁 (**done**) Overlapping segments in black, ✓ button in the middle of the chosen segment, green and clickable only when valid. Bounding rectangle follows the candidate. | The corner-cut example from `idea.txt` reproduces exactly in the app |
| M7  | Approve                           | **Done.** 1. Gluing, auto-glue walk, cleanup (§4.6), `validate_net()` (§3.4). 2. 👁 The ✓ button on the sheet and Ctrl+Enter accept the cut; you can keep cutting the new net. | All **11 hexomino nets** are reachable from the cross (core scenario test) and in the app |
| M8  | Undo / redo                       | **Done.** 1. `history.py` with every special rule (§5.2). 2. 👁 Ctrl+Z / Ctrl+Y and Edit menu items, in every state.                         | Table-driven history tests pass; works in the app |
| M9  | Projects                          | **Done.** 1. 👁 (**done**) Serialization of the editor state, history and point names (`PointLabels`), so debug labels stay the same after reopening; File → Open…, Save As… 2. 👁 (**done**) Save (Ctrl+S), New, the dirty flag and the unsaved-changes prompt (also on Quit). 3. 👁 (**done**) Startup flow (reopen the last project). 4. 👁 (**done**) Project settings dialog (area threshold). 5. (**done**) The session-recording state snapshot (§6.7) becomes the serialized project. | Save → restart → identical state with full undo/redo |
| M10 | Polish                            | 1. (**done**) Performance check at about 50 cuts (below). 2. 👁 (**done**) Cursor shapes (scissors, pencil, glue tube, a green plus over the middle circles, a red x over an inner point with CTRL held, Ctrl+click deletes it: `ui/sheet/cursors.py`, chosen by `CutTool.cursor_at`, which uses the same checks as the clicks); the approve button looks raised and has a tooltip. 3. 👁 (**done**) Ruler with SHIFT: the first segment horizontal/vertical, every next one parallel/perpendicular to the previous segment. 4. 👁 (**done**) Settings panel (Preferences, Style) instead of the View menu; the target area on the instrument panel instead of File → Project settings. 5. 👁 (**done**) Right click -> Move the origin: the shown and typed coordinates shift, the geometry doesn't. 6. Anything found while trying the app. Colour variants for the new cut line are in since M5 (halo and rings). | Smooth interaction with a heavily cut net |
| M11 | Packaging                         | PyInstaller one-folder build → `.deb` and/or AppImage for Ubuntu 24; later macOS (`.app`/`.dmg`) and Windows. GPL: every build carries LICENSE, and its release page links to the source of that very version (the tag's source archive) and names the PyQt6 and Qt versions inside | Install on a clean Ubuntu VM and run |

M7's "all 11 nets" scenario is the main acceptance test for the whole topology engine. It's written against the
core API with exact coordinates, so it doesn't need snapping.

**Performance at 50 approved random cuts** (116 perimeter edges, 34 regions; 1400×900, offscreen, debug labels on; a
mouse move and its repaint): hover 18 ms, the line following the mouse 23 ms, dragging an end of the line 29 ms.

- A point projected onto a cut lands on a grid along it, of at most 1/1000 unit (`project_onto`). The exact closest point
  would double the digits of the coordinates with every generation of cuts: 7000 digits at 45 cuts, with 12 s per cut.
- `NetItem` works out what needs exact arithmetic once per net. Nets never change once they're made.
- Dashes are drawn in one call per colour. `Vec` arithmetic skips the checks of its constructor.
- UI tests run Python's collector only between tests: it crashes Qt when it frees dead windows during another window's
  paint. A real session has one window, which is fine with the collector running constantly (checked at 8 million
  collections on a 50-cut project), but which Qt object is responsible hasn't been found out.

---

## Releases

- `./release.sh 1.2.0` (`--dry-run` to only check) makes a release: see `scripts/release.py` for what it checks
  (version format per PEP 440, clean tree, on master, pulled, tag new and not lower than the highest release, a
  non-empty "## Unreleased" section in CHANGELOG.md, ruff and the tests), then commits "Release v1.2.0" with the
  version and date in `cube_net/__init__.py` (the only place of the version; `pyproject.toml` reads it) and the
  changelog section given to the version, tags it (annotated) and pushes both at once. `RUN_RUFF` in the script turns
  the ruff step off.
- While working, changes go under "## Unreleased" in CHANGELOG.md: that becomes the release's notes.
- `./release.sh 1.2.0 --fix` (`--dry-run` too): when the workflow failed for a tag and the problem is fixed in new
  commits, the same version is tagged again on the fix: only for the latest release made by the script, still in
  master's history, with the package and the changelog still at that version, and never if GitHub has a published
  release of it (a draft blocks it too, if `$GITHUB_TOKEN` lets the script see drafts). The remote tag is deleted
  (only if it's the one checked) and the new one pushed with master, which starts the workflow again.
- `.github/workflows/release.yml` (GitHub Actions), on a pushed tag "v*":
  1. Check (Ubuntu 22.04): `python -m scripts.check_release` (the rules of the release script, for a tag pushed by
     hand too: on master, equal to `__version__`, not lower than other release tags, a non-empty "## 1.2.0 (...)"
     section in CHANGELOG.md, which becomes the notes), ruff, the tests.
  2. Build, on Ubuntu 22.04, Windows Server 2025 and macOS 15 (Apple silicon): `python -m scripts.build` runs
     PyInstaller (`packaging/cube_net.spec`), launch-tests the program (`--smoke-test`: shows the window, quits by
     itself, with throwaway settings), and packages it: an AppImage (appimagetool 1.9.1), an Inno Setup installer
     (`packaging/windows/cube_net.iss`: per user, no administrator rights, English or Russian, a fixed AppId) or a
     .dmg. Unsigned: Windows' SmartScreen and macOS' Gatekeeper warn once.
  3. A draft release with the three files, SHA256SUMS and the notes (a pre-release for -alpha/-beta/-rc), to be
     published by hand.
  Run by hand (Actions -> Release -> Run workflow, from any branch), it's a test build: the systems chosen (all, or
  one), the checks unless skipped, no release; the builds are kept a week under the run (Artifacts), named by their
  commit, after the version once a version is released (`scripts/build.py: label`). Run from a tag for all systems,
  it's the same as pushing the tag.
- Linux AppImage in the applications menu: `ui/desktop_integration.py` installs (and refreshes when the AppImage
  moved, removes) the desktop entry, icon and file type from the running AppImage into `~/.local/share`, with
  `Exec`/`TryExec` on the AppImage's path; the main window asks once (`menu_entry_dialog.py`, the `menu_entry`
  setting) and has a Preferences checkbox. The system's tools that refresh the desktop's databases run with the
  environment the system had (not PyInstaller's library path). `app.setDesktopFileName("cube-net")` and
  `StartupWMClass=Cube Net`: the Dock finds the icon. `AppRun` sets `GIO_MODULE_DIR` to an empty folder.
- Project files open from outside: `cube-net PROJECT_FILE` (`app.project_argument`; Windows and Linux), and
  `ui/file_requests.py` for macOS, which sends them as events. `.cubenet` is registered by the Windows installer
  (`[Registry]`), the macOS app (`Info.plist`: an exported type and a document type) and the AppImage
  (`packaging/linux/cube-net.desktop` with `MimeType`, and `cube-net.xml`).
- The icon: the default net, faces filled with the default colours, transparent around it. `scripts/make_icon.py`
  draws it from the net and the colours into `src/cube_net/ui/icons/cube_net.png` (the window icon, 256 px) and
  `packaging/icons/` (`.ico` for Windows, `.icns` for macOS); a test fails when they're out of date.
- The README's animation (`docs/media/readme-animation-net.png`, an animated PNG): `scripts/make_readme_animation.py`
  plays a cut with Help -> Help's engine (the real net and tools, from the torus project
  `src/cube_net/ui/help/demo/torus.cubenet` in its own style, no labels), records it and writes the APNG (only the changed rectangle of each frame). Run it again whenever
  the look changes (drawing, mouse pointers, the right click's menu, Place a vertex's window); the modules that define
  it say so, and a test fails when the first picture no longer matches the app.

## 8. Open questions and deferred topics

Deferred on purpose (per `idea.txt`):
- **Vertex circle sectors**: their orientation towards net faces, and possibly unequal sizes.

Resolved:
- Face colours, tiling, dashes, line and circle sizes and the grid are app settings (Settings → Style).
- Zoom limits: zooming in up to an app setting (1000 px per unit by default, 500 to 10000), zooming out until the net
  takes 50% of the screen (§6.2).
- Snapping: cut-line points snap to perimeter vertices, cuts and fold lines, and SHIFT restricts segments. No snapping
  to the unit grid, none for the ruler (only its SHIFT restriction, M10).
- Several user-made vertices on the same face are told apart by the vertex labels, which stay in the app (on by
  default, in releases too).
- "Save changes?" prompt on New/Open/Quit: yes (§6.6).
- Line widths, hitbox widths and vertex radii: constant in pixels (§6.3).
- Mouse input is rounded to 1/1000 unit until snapping exists (§1, `quantize()`).
- The success green differs from face 3's green (§6.5).
- Coordinates are shown with 3 decimals (§6.1, §6.3).

No open questions remain right now. New ones will be added here as milestones uncover them.
