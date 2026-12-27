from draw import (
    basket,
    broom,
    circle,
    crate,
    lamp,
    path,
    person,
    racks,
    rect,
    reel,
    room,
    scrap,
    shelf,
    slip,
    snail,
    table,
    visitor_pass,
    window,
)

WORKSHOP = room("#f0d9b0", "#a97a4e")
STORE = room("#c9d3df", "#8d8f9c")
DARK = room("#39415c", "#2f3042")
OFFICE = room("#e6d3e0", "#a98259")
ATTIC = room("#e9d9b8", "#a98259")


def bench(x: float = 90, y: float = 330, w: float = 420) -> str:
    return table(x, y, w, 170)


def store_front(face: str = "#3c3550", shut: bool = False) -> str:
    """The store from the yard: a wide hatch under a sign with a crate."""
    out = rect(60, 60, 440, 400, "#9aa8bb", 6, 4) + rect(150, 84, 260, 58, "#fdf8ea", 5, 6)
    out += path("M252 128 L252 104 L308 104 L308 128 Z M252 114 L308 114", "#c08a5a", 4)
    out += rect(120, 176, 320, 170, face, 6, 4)
    if shut:
        out += path(" ".join(f"M124 {y} L436 {y}" for y in range(196, 340, 22)), width=4, stroke="#69708c")
    return out + rect(96, 340, 368, 24, "#8a5a34", 5, 4)


STORY = {
    "film": "008-a-place-for-every-reel",
    "title": "A Place for Every Reel",
    "logline": "Forty reels go missing under a clean workbench, and the studio learns to give everything a name and a place.",
    "lesson": "Piece 8 of the AgentOS film studio: one S3 interface for every file, with MinIO at home and S3 on AWS, keys made in one place, and links that end.",
    "scenes": [
        {
            "title": "Under the bench",
            "prop": "reel",
            "panels": [
                {
                    "narration": "Every film leaves things behind: reels, sounds, slips from the library. Tomas kept them all under the workbench. It was close, it cost nothing, and only Tomas knew where anything was.",
                    "dialogue": [("tomas", "我找得到。", "I can find it.")],
                    "shot": "A workbench with a heap of reels, slips and paper below it; the film maker stands beside it with a hand on the hip.",
                    "characters": ["tomas"],
                    "props": ["reel"],
                    "draw": [
                        WORKSHOP,
                        window(590, 90),
                        bench(),
                        reel(170, 480, 0.95, 10, "reel-1"),
                        reel(262, 492, 0.85, 40, "reel-2"),
                        reel(216, 420, 0.8, 0, "reel-3"),
                        scrap(330, 505, -12, 0.9),
                        slip(400, 480, 14, 0.8),
                        reel(462, 490, 0.7, 20, "reel-4"),
                        person("tomas", 620, 560, "smile", "reach", "hip", 1.6),
                    ],
                },
                {
                    "narration": "On Friday the workshop was cleaned. On Monday the floor was shiny and forty reels were gone. The broom had done nothing wrong. Nobody had told it what was worth keeping.",
                    "dialogue": [("mara", "四十卷，全没了？", "All forty of them?")],
                    "shot": "The same workbench with nothing below it; the little runner stands with a broom, the director throws up her hands.",
                    "characters": ["pip", "mara"],
                    "props": ["broom"],
                    "draw": [
                        WORKSHOP,
                        window(40, 90),
                        bench(210, 330, 340),
                        path("M280 470 l14 -14 M300 486 l0 -20 M260 486 l-12 -14", width=4, stroke="#fdf8ea"),
                        path("M440 500 l14 -14 M460 516 l0 -20 M420 516 l-12 -14", width=4, stroke="#fdf8ea"),
                        person("pip", 120, 560, "worry", "hip", "reach", 1.5),
                        broom(246, 570, 1.25),
                        person("mara", 640, 560, "open", "wide", "wide", 1.5),
                    ],
                },
            ],
        },
        {
            "title": "The store across the yard",
            "prop": "crate",
            "panels": [
                {
                    "narration": "So the studio rented a store across the yard. It has one hatch and very long shelves. You hand something in, you say its name, and later you get it back by that name.",
                    "dialogue": [("quill", "叫什么名字？", "Under what name?")],
                    "shot": "The librarian stands behind the wide hatch of the store, shelves of crates behind; the film maker hands in a reel.",
                    "characters": ["quill", "tomas"],
                    "props": ["reel", "crate"],
                    "draw": [
                        room("#b9d7c0", "#a5a08f"),
                        store_front("#c9d3df"),
                        crate(182, 262, 1, 0.62, label="crate-1"),
                        crate(182, 336, 3, 0.62, label="crate-2"),
                        crate(378, 262, 2, 0.62, label="crate-3"),
                        crate(378, 336, 4, 0.62, label="crate-4"),
                        person("quill", 280, 496, "smile", "down", "down", 1.3, legs=False),
                        rect(96, 340, 368, 24, "#8a5a34", 5, 4),
                        rect(63, 364, 434, 94, "#9aa8bb", 0),
                        path("M60 364 L60 460 L500 460 L500 364", width=6),
                        reel(500, 356, 0.8),
                        person("tomas", 640, 570, "open", "reach", "hip", 1.6),
                    ],
                },
                {
                    "narration": "The name is the whole trick. First the number of the film, then the kind of thing, then the thing itself. Two films can both have a reel called snail, and the two never meet.",
                    "dialogue": [("quill", "先说片号。", "The film's number first.")],
                    "shot": "Two crates on a table, one with an orange label and one dot, one with a blue label and two dots; out of each looks a snail. The librarian points at them.",
                    "characters": ["quill"],
                    "props": ["crate", "snail"],
                    "draw": [
                        STORE,
                        table(40, 400, 500, 110),
                        crate(160, 400, 1, 1.45, [snail(-4, -78, 0.7, "snail-1")], "crate-1"),
                        crate(410, 400, 2, 1.45, [snail(-4, -78, 0.7, "snail-2")], "crate-2"),
                        person("quill", 660, 560, "smile", "point", "hip", 1.6),
                    ],
                },
                {
                    "narration": "There is a tiny store in the attic as well, with a single shelf. It has the same hatch and asks the same questions. Pip practised everything up there before the big one opened.",
                    "dialogue": [("pip", "一模一样！", "Exactly the same!")],
                    "shot": "An attic under a slanted roof with one short shelf of three crates; the little runner lifts an arm in joy.",
                    "characters": ["pip"],
                    "props": ["crate"],
                    "draw": [
                        ATTIC,
                        path("M3 3 L300 3 L3 230 Z", "#8a5a34", 5),
                        path("M797 3 L500 3 L797 230 Z", "#8a5a34", 5),
                        window(350, 40, 100, 100),
                        racks(60, 330, 2, 1, scale=1.15),
                        person("pip", 610, 560, "smile", "hip", "up", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "Two kinds of no",
            "prop": "crate",
            "panels": [
                {
                    "narration": "One morning a crate was missing. The store looked and said that it wasn't there. That is a real answer: the shelf was fine, the place was empty, and the scene had to be filmed again.",
                    "dialogue": [("tomas", "那就重拍。", "Then I film it again.")],
                    "shot": "Long shelves with crates and one empty place in the middle; the film maker looks at the gap with a hand at the chin.",
                    "characters": ["tomas"],
                    "props": ["crate"],
                    "draw": [
                        STORE,
                        racks(40, 70, 3, 3, empty=(4,), scale=1),
                        person("tomas", 655, 560, "flat", "point", "chin", 1.6),
                    ],
                },
                {
                    "narration": "Another morning the whole store was dark and the hatch stayed shut. That is no answer at all. The reels may be safe and sound, so nobody gives up a film. You wait a little and knock again.",
                    "dialogue": [("bo", "关门不等于没有。", "Closed doesn't mean empty.")],
                    "shot": "The store at night with its shutter down; the gatekeeper holds up a hand, the director waits with a lamp behind her.",
                    "characters": ["bo", "mara"],
                    "props": [],
                    "draw": [
                        DARK,
                        store_front("#4a5272", shut=True),
                        circle(716, 74, 30, "#f6e7a8", 3),
                        person("bo", 560, 565, "flat", "up", "hip", 1.5),
                        person("mara", 715, 570, "worry", "down", "chin", 1.4),
                    ],
                },
            ],
        },
        {
            "title": "Passes and baskets",
            "prop": "pass",
            "panels": [
                {
                    "narration": "Mara wanted to show a film to a friend in town. The studio gave her a paper pass for one reel, good for one hour. The friend went to the store with it, and nobody carried anything.",
                    "dialogue": [("mara", "只有一个小时？", "Only one hour?")],
                    "shot": "The director holds a paper pass with a small clock on it; behind her a window and a shelf.",
                    "characters": ["mara"],
                    "props": ["pass"],
                    "draw": [
                        OFFICE,
                        window(70, 90),
                        shelf(560, 90, 190, 2),
                        person("mara", 330, 565, "open", "hip", "reach", 1.75),
                        visitor_pass(530, 344, 1.25, -6),
                    ],
                },
                {
                    "narration": "Nobody carries a key to the store either. The door knows who works here, and what that work is. Pip may bring and fetch, and nothing more. A key that doesn't exist can't get lost.",
                    "dialogue": [("pip", "我没有钥匙。", "I have no key.")],
                    "shot": "A heavy door without a keyhole, with a round eye above it; the little runner stands before it with a crate, empty hand held out.",
                    "characters": ["pip"],
                    "props": ["crate"],
                    "draw": [
                        STORE,
                        rect(90, 90, 240, 368, "#69708c", 7, 6),
                        rect(116, 118, 188, 340, "#8397a6", 5, 4),
                        path("M210 118 L210 458", width=5),
                        rect(150, 26, 120, 50, "#fdf8ea", 5, 20),
                        circle(210, 51, 17, "#2f9bb3", 4),
                        circle(210, 51, 6, "#1f1a17", 1),
                        person("pip", 500, 565, "smile", "wide", "hip", 1.6),
                        crate(680, 560, 3, 1.25, [reel(0, -66, 0.8)]),
                    ],
                },
                {
                    "narration": "Cuttings and first tries go into the red basket by the door. It is emptied every night, and nobody has to think of it. Whatever matters has its place on the shelves.",
                    "dialogue": [("bo", "篮子每晚都倒。", "The basket goes every night.")],
                    "shot": "The gatekeeper points at a red basket full of film cuttings that stands by the shelves.",
                    "characters": ["bo"],
                    "props": ["basket", "crate"],
                    "draw": [
                        STORE,
                        racks(30, 80, 2, 3, scale=0.98),
                        lamp(600, 70),
                        basket(470, 560, 1.7),
                        person("bo", 655, 560, "smile", "point", "hip", 1.6),
                    ],
                },
                {
                    "narration": "Programmers call this an object store. Tiny in the attic or huge in the city, it is asked in the same way. And the workshop can be swept every Friday now.",
                    "dialogue": [("tomas", "扫吧！", "Sweep away!")],
                    "shot": "The clean workshop with one reel on the workbench; the little runner sweeps, the film maker spreads his arms.",
                    "characters": ["pip", "tomas"],
                    "props": ["broom", "reel"],
                    "draw": [
                        WORKSHOP,
                        window(330, 90),
                        bench(250, 340, 320),
                        reel(330, 294, 0.85),
                        person("pip", 110, 560, "smile", "hip", "reach", 1.5),
                        broom(236, 572, 1.25, 8),
                        person("tomas", 655, 560, "smile", "wide", "wide", 1.5),
                    ],
                },
            ],
        },
    ],
}
