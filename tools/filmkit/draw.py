"""Draw the studio's people, things and rooms as plain SVG shapes the book and the cartoon engine both accept.

A person is the engine's template (head at 0,-188), so the cartoon can move the arms, eyes and mouth.
"""

from collections.abc import Sequence

INK = "#1f1f24"
Point = tuple[float, float]


def path(d: str, fill: str = "none", width: float = 4, stroke: str = INK) -> str:
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def rect(x: float, y: float, w: float, h: float, fill: str, width: float = 4, rx: float = 0, stroke: str = INK) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def circle(x: float, y: float, r: float, fill: str, width: float = 4, stroke: str = INK) -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def ellipse(x: float, y: float, rx: float, ry: float, fill: str, width: float = 4, stroke: str = INK) -> str:
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def flat(x: float, y: float, w: float, h: float, fill: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'


def group(label: str, x: float, y: float, parts: Sequence[str], scale: float = 1, turn: float = 0) -> str:
    return (
        f'<g id="{label}" transform="translate({x} {y}) rotate({turn}) scale({scale} {scale})">'
        + "".join(parts)
        + "</g>"
    )


# ---------------------------------------------------------------- people

PEOPLE = {
    "pip": {"shirt": "#2f9bb3", "skin": "#c3d0da", "hair": "#8397a6", "legs": "#5c6f7d", "style": "robot"},
    "mara": {"shirt": "#e0a526", "skin": "#c98f66", "hair": "#2b1d1a", "legs": "#3d4660", "style": "bob"},
    "tomas": {"shirt": "#4c8a55", "skin": "#e6bd98", "hair": "#7a4a28", "legs": "#39443c", "style": "cap"},
    "bo": {"shirt": "#8d5a97", "skin": "#e9c7a4", "hair": "#b9b6bd", "legs": "#4a3a52", "style": "bun"},
    "quill": {"shirt": "#a8573f", "skin": "#8d5f42", "hair": "#e9e6de", "legs": "#4b3a33", "style": "scholar"},
}
MOUTHS = {
    "smile": path("M-8 -177 Q0 -168 8 -177", width=3),
    "flat": path("M-7 -175 L7 -175", width=3),
    "sad": path("M-7 -171 Q0 -178 7 -171", width=3),
    "open": path("M-7 -178 Q0 -162 7 -178 Z", fill="#7a2f2f", width=3),
    "worry": path("M-8 -173 Q-4 -177 0 -173 Q4 -169 8 -173", width=3),
}
ARMS: dict[str, tuple[Point, Point]] = {  # elbow and hand, for the right side; the left side is its mirror image
    "down": ((38, -120), (34, -88)),
    "up": ((50, -176), (46, -214)),
    "point": ((54, -146), (84, -156)),
    "hold": ((42, -122), (16, -120)),
    "hip": ((52, -124), (28, -98)),
    "chin": ((44, -124), (12, -158)),
    "wide": ((56, -138), (80, -122)),
    "reach": ((52, -132), (82, -118)),
}


def _hair(style: str, colour: str) -> str:
    if style == "robot":
        return (
            path("M-24 -196 Q-22 -214 0 -214 Q22 -214 24 -196 Q0 -205 -24 -196 Z", colour)
            + path("M-20 -209 L0 -213 L0 -230")
            + circle(0, -234, 6, "#f2c230")
        )
    if style == "bob":
        return path(
            "M-26 -192 Q-26 -218 0 -218 Q26 -218 26 -192 L24 -176 Q22 -200 6 -204 Q-14 -204 -22 -194 L-25 -176 Z",
            colour,
        )
    if style == "cap":
        return path("M-25 -196 Q-24 -218 0 -218 Q24 -218 25 -196 L40 -192 Q20 -200 -25 -196 Z", "#d8662f")
    if style == "bun":
        return circle(0, -219, 11, colour) + path(
            "M-24 -192 Q-22 -214 0 -214 Q24 -214 24 -192 Q12 -204 -24 -192 Z", colour
        )
    return path("M-25 -192 Q-34 -212 -14 -214 Q0 -224 14 -214 Q34 -212 25 -192 Q14 -204 -25 -192 Z", colour)


def _arm(side: int, pose: str, sleeve: str, skin: str) -> str:
    (ex, ey), (hx, hy) = ARMS[pose]
    d = f"M{28 * side} -152 L{ex * side} {ey} L{hx * side} {hy}"
    return path(d, width=20) + path(d, width=13, stroke=sleeve) + circle(hx * side, hy, 8, skin)


def person(
    name: str,
    x: float,
    y: float,
    face: str = "smile",
    left: str = "down",
    right: str = "down",
    scale: float = 1.45,
    turn: float = 0,
    legs: bool = True,
) -> str:
    look = PEOPLE[name]
    skin, shirt, trousers = look["skin"], look["shirt"], look["legs"]
    parts = []
    if legs:
        for foot in (-14, 14):
            d = f"M{round(foot * 0.8)} -88 L{foot} -6"
            parts += [path(d, width=23), path(d, width=16, stroke=trousers), ellipse(foot * 1.4, -2, 14, 6, INK, 2)]
    parts.append(path("M-30 -160 Q0 -170 30 -160 L26 -86 L-26 -86 Z", shirt, 5))
    if look["style"] == "robot":
        parts += [
            rect(-12, -140, 24, 18, "#eaf4f7", 3, 4),
            circle(-4, -131, 2.5, "#d8662f", 1),
            circle(5, -131, 2.5, "#4c8a55", 1),
        ]
    else:
        parts.append(path("M-8 -160 L0 -148 L8 -160", width=3))
    parts += [
        _arm(-1, left, shirt, skin),
        _arm(1, right, shirt, skin),
        circle(0, -188, 24, skin, 5),
        _hair(look["style"], look["hair"]),
    ]
    parts += [circle(-8, -190, 2.5, INK, 1), circle(8, -190, 2.5, INK, 1)]
    if look["style"] in ("scholar", "bun"):
        parts.append(
            path(
                "M-14 -190 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M2 -190 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M-2 -190 L2 -190",
                width=2,
            )
        )
    if look["style"] == "cap":
        parts.append(path("M-12 -184 Q-6 -177 0 -181 Q6 -177 12 -184 Q0 -186 -12 -184 Z", look["hair"], 2))
    parts.append(MOUTHS[face])
    return group(f"who:{name}", x, y, parts, scale, turn)


# ---------------------------------------------------------------- things


def ticket(
    x: float,
    y: float,
    ticks: Sequence[bool | None] = (True, True, True),
    scale: float = 1,
    turn: float = 0,
    label: str = "ticket",
    paper: str = "#fff6dc",
) -> str:
    """The run's ticket: a row for each field, with a tick, a cross, or nothing yet."""
    parts = [
        rect(-46, -62, 92, 124, paper, 5, 8),
        rect(-46, -62, 92, 22, "#d8662f", 4, 6),
        circle(0, -51, 5, "#fff6dc", 3),
    ]
    for row, state in enumerate(ticks):
        y0 = -28 + row * 27
        parts += [rect(-34, y0, 18, 18, "#ffffff", 3, 3), path(f"M-6 {y0 + 9} L32 {y0 + 9}", width=4, stroke="#8a8577")]
        if state is True:
            parts.append(path(f"M-31 {y0 + 9} L-26 {y0 + 15} L-16 {y0 + 1}", width=4, stroke="#2f8f5b"))
        elif state is False:
            parts.append(path(f"M-31 {y0 + 3} L-19 {y0 + 15} M-19 {y0 + 3} L-31 {y0 + 15}", width=4, stroke="#c23b30"))
    return group(f"prop:{label}", x, y, parts, scale, turn)


def ledger(x: float, y: float, scale: float = 1, turn: float = 0, open_: bool = True) -> str:
    if not open_:
        return group(
            "prop:ledger",
            x,
            y,
            [
                rect(-52, -66, 104, 132, "#7b3f35", 5, 6),
                rect(-38, -50, 76, 30, "#e9d9a8", 3, 3),
                path("M-40 -66 L-40 66", width=4),
            ],
            scale,
            turn,
        )
    lines = "".join(
        path(f"M{a} {-30 + 15 * i} L{a + 56} {-32 + 15 * i}", width=3, stroke="#8a8577")
        for a in (-70, 14)
        for i in range(5)
    )
    return group(
        "prop:ledger",
        x,
        y,
        [
            path("M-84 -52 Q-42 -64 0 -48 Q42 -64 84 -52 L84 48 Q42 36 0 52 Q-42 36 -84 48 Z", "#fff6dc", 5),
            path("M0 -48 L0 52", width=4),
            lines,
        ],
        scale,
        turn,
    )


def scrap(x: float, y: float, turn: float = 0, scale: float = 1, label: str = "scrap") -> str:
    return group(
        f"prop:{label}",
        x,
        y,
        [
            path("M-34 -24 L30 -28 L36 18 L10 26 L-30 22 Z", "#f7f3e8", 4),
            path("M-20 -10 Q-8 -18 2 -8 T22 -10 M-18 6 Q-4 -2 8 8 T20 6", width=3, stroke="#8a8577"),
        ],
        scale,
        turn,
    )


def reel(x: float, y: float, scale: float = 1, turn: float = 0, label: str = "reel") -> str:
    holes = "".join(circle(a, b, 11, "#f2ead6", 3) for a, b in ((0, -26), (25, -8), (15, 21), (-15, 21), (-25, -8)))
    return group(f"prop:{label}", x, y, [circle(0, 0, 50, "#8397a6", 6), holes, circle(0, 0, 7, INK, 2)], scale, turn)


def snail(x: float, y: float, scale: float = 1, label: str = "snail") -> str:
    """The studio's film star."""
    return group(
        f"prop:{label}",
        x,
        y,
        [
            path("M-70 30 Q-40 16 0 18 Q40 18 52 -10 Q58 -34 74 -30 Q90 -24 82 0 Q76 32 40 36 Z", "#e8c987", 5),
            circle(-6, -8, 34, "#d8662f", 5),
            path("M-6 -8 q10 -10 14 2 q2 16 -14 16 q-20 -2 -18 -20 q4 -20 26 -18", width=4),
            path("M72 -30 L68 -54 M82 -26 L92 -48", width=4),
            circle(68, -57, 4, INK, 1),
            circle(93, -51, 4, INK, 1),
            path("M70 -8 Q76 -4 82 -10", width=3),
        ],
        scale,
    )


RULES = (
    rect(-60, -13, 34, 24, "#2f9bb3", 3, 3) + path("M-52 -13 L-52 11 M-34 -13 L-34 11", width=3),
    circle(-43, 0, 14, "#e0a526", 3) + path("M-43 -7 L-43 7", width=3),
    path("M-60 6 q8 -20 14 -2 q6 12 12 -6 q4 -8 10 4", width=3, stroke="#2d5d8a"),
    path("M-58 -10 L-28 -10 L-28 8 L-42 8 L-48 15 L-48 8 L-58 8 Z", "#d8662f", 3),
)


def board(x: float, y: float, states: tuple[bool | None, ...] = (None,) * 4, scale: float = 1) -> str:
    """The four rules, each with a tick, a cross, or nothing yet."""
    parts = [rect(-80, -98, 160, 196, "#fff6dc", 6, 6), circle(0, -98, 7, "#c23b30", 3)]
    for row, (icon, state) in enumerate(zip(RULES, states, strict=True)):
        y0 = -66 + row * 44
        parts += [group(f"part:rule-{row + 1}", 0, y0, [icon]), path(f"M-14 {y0} L34 {y0}", width=4, stroke="#8a8577")]
        if state is True:
            parts.append(path(f"M46 {y0} L54 {y0 + 9} L68 {y0 - 10}", width=5, stroke="#2f8f5b"))
        elif state is False:
            parts.append(path(f"M48 {y0 - 9} L66 {y0 + 9} M66 {y0 - 9} L48 {y0 + 9}", width=5, stroke="#c23b30"))
    return group("prop:board", x, y, parts, scale)


def hatch(x: float, y: float, scale: float = 1, from_behind: bool = False) -> str:
    """The hatch in the wall: open with its bell in front, a closed shutter behind."""
    hole = [rect(-72, -62, 144, 124, "#7a4f35", 6, 5), rect(-56, -46, 112, 96, "#3c3550", 4)]
    if from_behind:
        hole += [path(f"M-56 {y0} L56 {y0}", width=9, stroke="#c08a5a") for y0 in range(-38, 50, 16)]
    else:
        hole += [
            path("M88 -34 Q88 -62 104 -62 Q120 -62 120 -34 L126 -26 L82 -26 Z", "#e0a526", 4),
            circle(104, -21, 5, INK, 1),
        ]
    return group("prop:hatch", x, y, [*hole, rect(-84, 50, 168, 16, "#8f6144", 5, 4)], scale)


def key(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    teeth = path("M0 14 L0 58 M0 42 L16 42 M0 56 L16 56", width=12) + path(
        "M0 14 L0 57 M0 42 L15 42 M0 56 L15 56", width=5, stroke="#e0a526"
    )
    return group("prop:key", x, y, [teeth, circle(0, 0, 17, "#e0a526", 5), circle(0, 0, 6, "#fff6dc", 3)], scale, turn)


def typewriter(x: float, y: float, scale: float = 1) -> str:
    """The tin typewriter, wound up by the key in its side: it needs nobody, and always writes the same."""
    keys = [
        circle(a, b, 5, "#fff6dc", 2) for b, row in ((14, range(-40, 41, 16)), (28, range(-48, 49, 16))) for a in row
    ]
    return group(
        "prop:typewriter",
        x,
        y,
        [
            rect(-30, -78, 60, 50, "#fff6dc", 4, 3),
            path("M-20 -64 L20 -64 M-20 -53 L12 -53", width=3, stroke="#8a8577"),
            rect(-62, -38, 124, 18, "#5f6d78", 5, 8),
            path("M-50 -20 L50 -20 L68 42 L-68 42 Z", "#8397a6", 5),
            path("M60 8 L84 8", width=6),
            circle(92, -2, 10, "#e0a526", 4),
            circle(92, 18, 10, "#e0a526", 4),
            *keys,
        ],
        scale,
    )


def slip(x: float, y: float, turn: float = 0, scale: float = 1, stripe: str = "#4c8a55", label: str = "slip") -> str:
    """A library slip: a few lines copied from a book, and a stripe in the colour of that book."""
    lines = path("M-30 -6 L30 -6 M-30 6 L24 6 M-30 18 L12 18", width=3, stroke="#8a8577")
    return group(
        f"prop:{label}",
        x,
        y,
        [rect(-40, -28, 80, 56, "#fdf8ea", 4, 4), rect(-40, -28, 80, 13, stripe, 3, 3), lines],
        scale,
        turn,
    )


def cabinet(x: float, y: float, scale: float = 1) -> str:
    """The library's cabinet, with a drawer for every film. It stands on `y`."""
    parts = [rect(-110, -250, 220, 250, "#8a5a34", 6, 6)]
    for row in range(3):
        for column in range(2):
            left, top = -98 + column * 100, -238 + row * 78
            parts += [rect(left, top, 94, 68, "#b98a5a", 4, 4), circle(left + 47, top + 44, 6, "#e0a526", 3)]
            parts.append(rect(left + 27, top + 12, 40, 16, "#fdf8ea", 3, 2))
    return group("prop:cabinet", x, y, parts, scale)


def tray(x: float, y: float, tickets: int, scale: float = 1) -> str:
    """Where work waits until somebody takes it away."""
    papers = [ticket(-10 + 16 * i, -34, (None, None, None), 0.4, -14 + 13 * i) for i in range(tickets)]
    return group("prop:tray", x, y, [*papers, path("M-58 -26 L-48 6 L48 6 L58 -26 Z", "#69708c", 5)], scale)


def fish(x: float, y: float, scale: float = 1) -> str:
    body = path("M-60 0 Q-20 -38 34 0 Q-20 38 -60 0 Z M30 0 L62 -22 L56 0 L62 22 Z", "#2f9bb3", 5)
    return group(
        "prop:fish", x, y, [body, circle(-36, -6, 5, "#fdf8ea", 3), path("M-14 -16 Q-6 0 -14 16", width=3)], scale
    )


def sack(x: float = 0, y: float = 0, scale: float = 1, *, whole: bool = False) -> str:
    """A sack that comes in from the right and has no end, or a small one that has."""
    if whole:
        d = "M52 318 Q34 236 112 228 Q142 168 210 188 Q262 144 318 184 Q376 226 350 318 Q200 340 52 318 Z"
        folds = "M116 236 Q142 262 124 300 M214 194 Q234 240 212 296 M306 184 Q322 236 304 296"
    else:
        d = "M330 548 Q300 430 420 420 Q470 340 580 372 Q640 300 740 330 L797 330 L797 560 Q560 580 330 548 Z"
        folds = "M430 432 Q470 470 440 520 M590 382 Q620 440 590 510 M720 340 Q740 420 715 500"
    return group("prop:sack", x, y, [path(d, "#d9b98a", 6), path(folds, width=4)], scale)


STRIPES = ("#d8662f", "#2f9bb3", "#e0a526", "#8d5a97", "#4c8a55")


def crate(x: float, y: float, dots: int = 1, scale: float = 1, parts: Sequence[str] = (), label: str = "crate") -> str:
    """A crate of the store, open at the top. Its coloured label has one dot for the first film, two for the second."""
    front = [
        rect(-70, -64, 140, 64, "#c08a5a", 5, 4),
        path("M-70 -44 L70 -44 M-70 -20 L70 -20", width=3, stroke="#8a5a34"),
        rect(-34, -54, 68, 34, STRIPES[(dots - 1) % len(STRIPES)], 4, 4),
        *(circle(-9 * (dots - 1) + 18 * dot, -37, 6, "#fdf8ea", 2) for dot in range(dots)),
    ]
    return group(f"prop:{label}", x, y, [*parts, *front], scale)


def racks(x: float, y: float, columns: int, rows: int, empty: tuple[int, ...] = (), scale: float = 1) -> str:
    """The long shelves of the store; their feet are on the floor. `empty` counts the places from the top left."""
    out = ""
    for row in range(rows):
        base = y + (row + 1) * 96 * scale
        for column in range(columns):
            if row * columns + column not in empty:
                spot = x + (84 + column * 156) * scale
                out += crate(spot, base, 1 + (row * columns + column) % 4, 0.92 * scale, label=f"crate-{row}{column}")
        out += rect(x, base, (156 * columns + 12) * scale, 12 * scale, "#69708c", 4)
    sides = "".join(
        rect(at, y, 12 * scale, 480 - y, "#69708c", 4) for at in (x - 6 * scale, x + (156 * columns + 6) * scale)
    )
    return out + sides


def visitor_pass(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    """A paper pass for one reel, with a clock that says how long it is good."""
    return group(
        "prop:pass",
        x,
        y,
        [
            rect(-62, -38, 124, 76, "#fdf8ea", 5, 8),
            rect(-62, -38, 26, 76, "#2f9bb3", 4, 6),
            circle(14, 0, 25, "#ffffff", 4),
            path("M14 -14 L14 0 L25 7", width=4, stroke="#c23b30"),
        ],
        scale,
        turn,
    )


def basket(x: float, y: float, scale: float = 1, *, full: bool = True) -> str:
    """The red basket for cuttings. It stands on `y`."""
    cuttings = path(
        "M-30 -78 q-16 -34 8 -32 q18 4 6 26 M0 -78 q4 -46 22 -30 q12 14 -4 28 M22 -78 q24 -26 26 -4", width=8
    ) + path(
        "M-30 -78 q-16 -34 8 -32 q18 4 6 26 M0 -78 q4 -46 22 -30 q12 14 -4 28 M22 -78 q24 -26 26 -4",
        width=3,
        stroke="#8397a6",
    )
    weave = path("M-40 -52 L40 -52 M-37 -28 L37 -28 M-16 -78 L-12 0 M16 -78 L12 0", width=3, stroke="#7a2f2f")
    body = [path("M-46 -78 L46 -78 L36 0 L-36 0 Z", "#c23b30", 5), weave]
    return group("prop:basket", x, y, [cuttings, *body] if full else body, scale)


def broom(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    """It stands on its bristles at `y`."""
    stick = path("M0 -60 L0 -250", width=13) + path("M0 -60 L0 -248", width=6, stroke="#c08a5a")
    hair = path("M-14 -66 L14 -66 L38 0 L-38 0 Z", "#e0a526", 5) + path("M-12 -4 L-6 -56 M12 -4 L6 -56", width=3)
    return group("prop:broom", x, y, [stick, hair], scale, turn)


def camera(x: float, y: float, scale: float = 1, body: str = "#3c3550") -> str:
    """A film camera on three legs that looks to the right. It stands on `y`."""
    return group(
        "prop:camera",
        x,
        y,
        [
            path("M0 -120 L-46 0 M0 -120 L46 0 M0 -120 L4 -4", width=9),
            circle(-24, -196, 25, "#8397a6", 5),
            circle(24, -196, 25, "#8397a6", 5),
            circle(-24, -196, 7, "#f2ead6", 3),
            circle(24, -196, 7, "#f2ead6", 3),
            rect(-50, -174, 100, 58, body, 5, 6),
            path("M50 -160 L82 -172 L82 -118 L50 -130 Z", "#69708c", 5),
            circle(-28, -146, 7, "#c23b30", 3),
        ],
        scale,
    )


def token(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    """The round number that a film house gives for a job."""
    return group(
        "prop:token",
        x,
        y,
        [circle(0, 0, 24, "#e0a526", 5), path("M-8 -11 L-11 11 M8 -11 L5 11 M-14 -4 L13 -4 M-15 5 L12 5", width=3)],
        scale,
        turn,
    )


def clock(x: float, y: float, scale: float = 1, minutes: int = 10) -> str:
    """An alarm clock. The red slice is the time that is still to wait."""
    end = {5: "12 -21", 10: "21 -12", 20: "21 12", 30: "0 24"}[minutes]
    return group(
        "prop:clock",
        x,
        y,
        [
            path("M-20 24 L-28 36 M20 24 L28 36", width=6),
            circle(-20, -28, 10, "#e0a526", 4),
            circle(20, -28, 10, "#e0a526", 4),
            circle(0, 0, 32, "#fdf8ea", 5),
            path(f"M0 0 L0 -24 A24 24 0 0 1 {end} Z", "#c23b30", 3),
            circle(0, 0, 4, INK, 1),
        ],
        scale,
    )


def bell(x: float, y: float, scale: float = 1) -> str:
    """The big bell under the ceiling, which says that the shift is over."""
    return group(
        "prop:bell",
        x,
        y,
        [
            path("M0 -58 L0 -36", width=6),
            path("M-32 24 Q-26 10 -26 -10 Q-26 -38 0 -38 Q26 -38 26 -10 Q26 10 32 24 Z", "#e0a526", 5),
            circle(0, 31, 8, "#8a5a34", 4),
        ],
        scale,
    )


def strip(
    x: float, y: float, frames: Sequence[str | None], scale: float = 1, turn: float = 0, label: str = "strip"
) -> str:
    """A strip of film, one picture for each scene. `None` is a scene that isn't there yet."""
    wide = 104 * len(frames)
    left = -wide / 2
    parts = [rect(left - 8, -58, wide + 16, 116, "#2f3042", 5, 5)]
    for number, colour in enumerate(frames):
        x0 = left + 104 * number + 6
        parts += [flat(x0 + 10 + 24 * hole, y0, 11, 9, "#f2ead6") for hole in range(4) for y0 in (-51, 42)]
        parts.append(rect(x0, -34, 92, 68, colour or "#59608a", 4, 3))
        if colour is None:
            parts.append(path(f"M{x0 + 32} -14 L{x0 + 60} 14 M{x0 + 60} -14 L{x0 + 32} 14", width=8, stroke="#e8675a"))
        else:
            parts.append(path(f"M{x0 + 8} 24 L{x0 + 34} -6 L{x0 + 52} 14 L{x0 + 66} 0 L{x0 + 84} 24", width=4))
    return group(f"prop:{label}", x, y, parts, scale, turn)


def thread(x: float, y: float, pins: Sequence[tuple[float, float]], scale: float = 1, label: str = "thread") -> str:
    """The yellow thread of one film: it goes from pin to pin, and at each pin hangs a tag."""
    line = "M" + " L".join(f"{across} {down}" for across, down in pins)
    parts = [path(line, width=9), path(line, width=4, stroke="#e0a526")]
    for across, down in pins:
        tag = f"M{across} {down} l-15 16 l0 34 l30 0 l0 -34 Z"
        lines = f"M{across - 8} {down + 28} l16 0 M{across - 8} {down + 38} l10 0"
        parts += [
            path(tag, "#fdf8ea", 4),
            path(lines, width=3, stroke="#8a8577"),
            circle(across, down, 6, "#c23b30", 3),
        ]
    return group(f"prop:{label}", x, y, parts, scale)


def threads(x: float, y: float, rows: Sequence[tuple[float, float, str]], scale: float = 1) -> str:
    """The thread cut at its pins, one piece under the other: where each step began, and how long it took."""
    high = 34 * len(rows) + 22
    parts = [rect(-170, -high / 2, 340, high, "#fdf8ea", 5, 6)]
    for number, (begin, long, colour) in enumerate(rows):
        down = -high / 2 + 28 + 34 * number
        parts.append(path(f"M{begin - 150} {down} l{long} 0", width=15))
        parts.append(path(f"M{begin - 150} {down} l{long} 0", width=8, stroke=colour))
    return group("prop:threads", x, y, parts, scale)


def page(x: float, y: float, scale: float = 1, turn: float = 0, changed: bool = True) -> str:
    """A page of a script. In a changed one an old line is crossed out in red, with the new one in green below it."""
    parts = [rect(-62, -80, 124, 160, "#fdf8ea", 5, 4)]
    grey, red, green = "#8a8577", "#c23b30", "#2f8f5b"
    for y0, end in ((-58, 30), (-40, 44), (40, 44), (58, 20)):
        parts.append(path(f"M-46 {y0} L{end} {y0}", width=5, stroke=grey))
    if changed:
        parts += [flat(-54, -26, 108, 24, "#f3c9c0"), flat(-54, 4, 108, 24, "#c4e2c8")]
        parts += [path("M-46 -14 L34 -14", width=5, stroke=grey), path("M-52 -14 L44 -14", width=3, stroke=red)]
        parts.append(path("M-46 16 L46 16", width=6, stroke=green))
    else:
        parts += [path(f"M-46 {y0} L38 {y0}", width=5, stroke=grey) for y0 in (-20, 0, 20)]
    return group("prop:page", x, y, parts, scale, turn)


def lamps(x: float, y: float, states: Sequence[bool | None], scale: float = 1) -> str:
    """A lamp for each scene: green with a tick, red with a cross, yellow while it is being filmed."""
    wide = 70 * len(states)
    parts = [rect(-wide / 2 - 6, 26, wide + 12, 18, "#8a5a34", 5, 5)]
    for number, state in enumerate(states):
        x0 = -wide / 2 + 35 + 70 * number
        colour = {True: "#8fcf9f", False: "#e8675a", None: "#f6d877"}[state]
        parts += [rect(x0 - 11, 14, 22, 14, "#7d7a86", 4, 2), circle(x0, -8, 25, colour, 5)]
        if state is True:
            parts.append(path(f"M{x0 - 11} -8 L{x0 - 3} 2 L{x0 + 12} -18", width=5))
        elif state is False:
            parts.append(path(f"M{x0 - 9} -17 L{x0 + 9} 1 M{x0 + 9} -17 L{x0 - 9} 1", width=5))
        else:
            parts += [circle(x0 + dot, -8, 3, INK, 1) for dot in (-10, 0, 10)]
    return group("prop:lamps", x, y, parts, scale)


def desk(x: float, y: float, parts: Sequence[str] = (), scale: float = 1, *, on: bool = True) -> str:
    """The desk where the studio can be seen: a table with a big pale sheet in a frame, or a dark one."""
    wood = "#8a5a34"
    stand = [
        path("M-26 -78 L-26 -96 L26 -96 L26 -78 Z", "#7d7a86"),
        rect(-150, -78, 300, 20, wood, 5, 4),
        rect(-132, -58, 18, 58, wood, 4),
        rect(114, -58, 18, 58, wood, 4),
        rect(-128, -270, 256, 174, "#d8662f", 6, 10),
        rect(-114, -256, 228, 146, "#fdf8ea" if on else "#3a3548", 4, 4),
    ]
    return group("prop:desk", x, y, [*stand, *parts], scale)


def suitcase(x: float, y: float, scale: float = 1, parts: Sequence[str] = (), *, open_: bool = True) -> str:
    """A red suitcase that stands on (x, y). Open, it has a dark lid behind and room for things."""
    red, dark, brass = "#c2543f", "#7a3a30", "#e0a526"
    if not open_:
        shut = [
            path("M-34 -150 L-34 -176 L34 -176 L34 -150", width=12),
            path("M-34 -150 L-34 -176 L34 -176 L34 -150", width=5, stroke=dark),
            rect(-140, -150, 280, 150, red, 6, 14),
            path("M-140 -78 L140 -78", width=4),
            rect(-86, -92, 26, 28, brass, 4, 4),
            rect(60, -92, 26, 28, brass, 4, 4),
        ]
        return group("prop:suitcase", x, y, [*shut, *parts], scale)
    lid = [rect(-150, -250, 300, 160, red, 6, 14), rect(-134, -236, 268, 146, dark, 4, 8)]
    front = [rect(-160, -92, 320, 92, red, 6, 12), rect(-13, -60, 26, 28, brass, 4, 4)]
    return group("prop:suitcase", x, y, [*lid, *parts, *front], scale)


def plug(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    """A big plug with two pins and a cable."""
    parts = [
        path("M0 34 Q0 70 30 74 T64 104", width=9),
        rect(-16, -52, 9, 30, "#d9d4c6", 3, 2),
        rect(7, -52, 9, 30, "#d9d4c6", 3, 2),
        path("M-28 -24 L28 -24 L28 8 Q28 36 0 36 Q-28 36 -28 8 Z", "#4c8a55", 5),
    ]
    return group("prop:plug", x, y, parts, scale, turn)


def blueprint(x: float, y: float, scale: float = 1, turn: float = 0) -> str:
    """Blue paper with the plan of a hall: what there should be."""
    white = "#eaf4f7"
    parts = [
        rect(-120, -78, 240, 156, "#2f6f9f", 5, 4),
        rect(-92, -54, 184, 108, "none", 4, 0, white),
        path("M-20 -54 L-20 10 M-20 34 L-20 54 M-20 -8 L92 -8 M36 -8 L36 54", width=4, stroke=white),
        path("M-92 10 A30 30 0 0 1 -62 40", width=3, stroke=white),
        circle(36, -32, 9, "none", 3, white),
    ]
    return group("prop:blueprint", x, y, parts, scale, turn)


def hall(x: float, y: float, scale: float = 1, *, odd: bool = False, fill: str = "#d9b98a") -> str:
    """A big hall with a round roof that stands on `y`. An odd one has its door on the roof."""
    door = [rect(-20, -62, 40, 62, "#8a5a34", 4, 3), circle(10, -30, 3, "#e0a526", 2)]
    parts = [path("M-130 -100 Q0 -210 130 -100 Z", "#c2543f", 5), rect(-120, -100, 240, 100, fill, 5)]
    parts += [rect(x0, -76, 34, 34, "#a9dcea", 4) for x0 in (-98, 64)]
    parts.append(group("part:door", 40, -128, door, 1, 14) if odd else "".join(door))
    return group("prop:hall", x, y, parts, scale)


def checklist(x: float, y: float, rows: Sequence[bool | None], scale: float = 1, turn: float = 0) -> str:
    """A clipboard. A row has a green plus for a thing to build, a red minus for one to tear down, or nothing."""
    high = 44 + 30 * len(rows)
    parts = [rect(-66, -high / 2, 132, high, "#c08a5a", 5, 6), rect(-54, -high / 2 + 14, 108, high - 26, "#fdf8ea", 3)]
    parts.append(rect(-22, -high / 2 - 8, 44, 18, "#7d7a86", 4, 4))
    for number, row in enumerate(rows):
        y0 = -high / 2 + 38 + 30 * number
        parts.append(path(f"M-14 {y0} L42 {y0}", width=5, stroke="#8a8577"))
        if row is not None:
            down = "" if row is False else f" M-32 {y0 - 9} L-32 {y0 + 9}"
            parts.append(path(f"M-42 {y0} L-22 {y0}{down}", width=6, stroke="#2f8f5b" if row else "#c23b30"))
    return group("prop:checklist", x, y, parts, scale, turn)


def form(x: float, y: float, scale: float = 1, turn: float = 0, filled: int = 3) -> str:
    """The printed form: grey lines that are always the same, yellow blanks to fill in."""
    parts = [rect(-70, -90, 140, 180, "#fdf8ea", 5, 4), rect(-54, -76, 108, 16, "#2f9bb3", 3, 3)]
    for number, y0 in enumerate((-38, 6, 50)):
        parts.append(path(f"M-54 {y0} L-6 {y0} M-54 {y0 + 16} L-20 {y0 + 16}", width=5, stroke="#8a8577"))
        parts.append(rect(6, y0 - 12, 50, 30, "#f6d877", 3, 3))
        if number < filled:
            parts.append(path(f"M14 {y0 + 6} q8 -14 14 0 q6 12 18 -4", width=4))
    return group("prop:form", x, y, parts, scale, turn)


def coat(x: float, y: float, scale: float = 1, fill: str = "#2f9bb3") -> str:
    """A work coat on its hook, which is at (x, y)."""
    parts = [
        path("M0 0 q14 -14 14 -24 q0 -14 -14 -14", width=5),
        path(
            "M-20 0 L20 0 L54 26 L70 104 L46 110 L38 66 L40 150 L-40 150 L-38 66 L-46 110 L-70 104 L-54 26 Z", fill, 5
        ),
        path("M0 4 L0 150 M-20 0 L0 24 L20 0", width=4),
        rect(10, 92, 24, 26, "#e0a526", 3, 2),
    ]
    return group("prop:coat", x, y, parts, scale)


def picture(x: float, y: float, parts: Sequence[str] = (), scale: float = 1) -> str:
    """The big white cloth on the wall, with what is shown on it."""
    cloth = [rect(-170, -110, 340, 220, "#fdf8ea", 7, 4), rect(-184, -124, 368, 18, "#8a5a34", 5, 6)]
    return group("prop:picture", x, y, [*cloth, *parts], scale)


def box(x: float, y: float, w: float, h: float, fill: str, label: str, parts: Sequence[str] = ()) -> str:
    return group(f"prop:{label}", x, y, [rect(-w / 2, -h, w, h, fill, 5, 6), *parts])


# ---------------------------------------------------------------- rooms


def room(wall: str = "#f3dfb8", floor: str = "#b98a5a", line: float = 455) -> str:
    boards = "".join(
        path(f"M{x} {line} L{max(4, x - 60 + x * 0.15)} 600", width=2, stroke="#8f6841") for x in range(40, 800, 110)
    )
    return (
        flat(0, 0, 800, 600, wall)
        + flat(0, line, 800, 600 - line, floor)
        + boards
        + path(f"M0 {line} L800 {line}", width=5)
    )


def window(x: float, y: float, w: float = 130, h: float = 130, night: bool = False) -> str:
    sky = "#26365e" if night else "#a9dcea"
    extra = (
        circle(x + w * 0.7, y + h * 0.3, 12, "#f6e7a8", 2)
        if night
        else path(f"M{x + 20} {y + h * 0.4} q-10 -18 12 -18 q8 -18 26 -6 q22 -4 14 24 z", "#ffffff", 2)
    )
    return (
        rect(x, y, w, h, sky, 6)
        + extra
        + path(f"M{x + w / 2} {y} L{x + w / 2} {y + h} M{x} {y + h / 2} L{x + w} {y + h / 2}", width=4)
    )


def table(x: float, y: float, w: float, h: float = 90, top: str = "#8a5a34") -> str:
    return rect(x + 18, y + 16, 16, h, top, 4) + rect(x + w - 34, y + 16, 16, h, top, 4) + rect(x, y, w, 20, top, 5, 4)


def shelf(x: float, y: float, w: float, rows: int = 2) -> str:
    colours = ["#d8662f", "#2f9bb3", "#e0a526", "#4c8a55", "#8d5a97", "#f2ead6"]
    out = ""
    for row in range(rows):
        base = y + 72 * (row + 1)
        out += rect(x, base, w, 10, "#7a5030", 4)
        place, index = x + 10, row
        while place < x + w - 24:
            height = 40 + (index * 13) % 22
            out += rect(place, base - height, 17, height, colours[index % len(colours)], 3)
            place, index = place + 20, index + 1
    return out


def lamp(x: float, y: float) -> str:
    return (
        path(f"M{x} 0 L{x} {y}", width=4)
        + path(f"M{x - 34} {y + 28} Q{x} {y - 24} {x + 34} {y + 28} Z", "#d8662f", 5)
        + ellipse(x, y + 30, 14, 7, "#f6e7a8", 3)
    )


def screen(x: float, y: float, w: float = 230, h: float = 150, fill: str = "#fdf8ea") -> str:
    return path(
        f"M{x + 20} {y + h} L{x - 10} {y + h + 110} M{x + w - 20} {y + h} L{x + w + 10} {y + h + 110}", width=7
    ) + rect(x, y, w, h, fill, 7, 4)


def svg(*parts: str, width: int = 800, height: int = 600) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        + "".join(parts)
        + "</svg>\n"
    )
