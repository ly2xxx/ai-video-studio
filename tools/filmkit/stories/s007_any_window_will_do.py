from draw import (
    circle,
    ellipse,
    fish,
    flat,
    group,
    key,
    lamp,
    ledger,
    path,
    person,
    rect,
    room,
    sack,
    scrap,
    slip,
    snail,
    table,
    ticket,
    tray,
    window,
)

HALL = room("#cfe0d6", "#a98259")
EVENING = room("#5d6f86", "#5a4a4c")
GLASS = "#eef6f3"
COLOURS = ("#d8662f", "#2f9bb3", "#e0a526", "#8d5a97")


def hole(
    x: float, who: str = "", face: str = "smile", left: str = "down", right: str = "down", dark: bool = False
) -> str:
    """One window of the counter, and who sits behind it. The counter is drawn over the lower half."""
    back = rect(x - 78, 138, 156, 200, "#39415c" if dark else GLASS, 6, 5)
    return back + (person(who, x, 492, face, left, right, 1.35, legs=False) if who else "")


def counter(xs: tuple[float, ...], shut: tuple[int, ...] = (), left: float = 0, right: float = 800) -> str:
    """The counter in front of its windows, each under a sign of its own colour."""
    start, end = left + 2.5, min(right + 10, 797.5)  # its outline ends at the picture's edge
    out = rect(start, 336, end - start, 130, "#8a5a34", 6) + rect(start, 322, end - start, 24, "#a8703f", 5)
    for number, x in enumerate(xs):
        out += rect(x - 78, 104, 156, 36, COLOURS[number], 5, 6)
        out += "".join(circle(x - 14 * number + 28 * dot, 122, 6, "#fdf8ea", 2) for dot in range(number + 1))
        out += rect(x - 62, 366, 124, 78, "none", 3, 4, "#6d4526")
        if number in shut:
            out += rect(x - 78, 138, 156, 184, "#b9a98c", 6, 5) + path(
                " ".join(f"M{x - 72} {y} L{x + 72} {y}" for y in range(168, 320, 30)), width=3
            )
    return out


def soup(x: float, y: float) -> str:
    steam = path("M-16 -34 Q-24 -48 -14 -60 M8 -34 Q0 -48 10 -62", width=4, stroke="#fdf8ea")
    return group(
        "prop:soup",
        x,
        y,
        [path("M-44 -24 Q-36 10 0 10 Q36 10 44 -24 Z", "#c23b30", 5), ellipse(0, -24, 44, 9, "#e0a526", 4), steam],
    )


THREE = (150, 400, 650)

STORY = {
    "film": "007-any-window-will-do",
    "title": "Any Window Will Do",
    "logline": "A counter with one window, a long lunch, and a big book that lets everybody help everybody.",
    "lesson": "Piece 7 of the AgentOS film studio: an API whose copies keep nothing to themselves. Each one checks, writes down, queues and answers at once.",
    "scenes": [
        {
            "title": "One window",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "The studio has a counter where people ask for films. For years it had one window, and behind it sat Bo, who listened to every wish and never wrote one down.",
                    "dialogue": [("bo", "都在我脑子里。", "It is all up here.")],
                    "shot": "A counter with one window; the gatekeeper sits behind it, a finger at the chin, the director and the film maker stand in line.",
                    "characters": ["bo", "tomas", "mara"],
                    "props": [],
                    "draw": [
                        HALL,
                        hole(250, "bo", "smile", "down", "chin"),
                        counter((250,), right=470),
                        person("tomas", 470, 555, "open", "point", "hip", 1.45),
                        person("mara", 660, 555, "flat", "hip", "down", 1.45),
                    ],
                },
                {
                    "narration": "Then Bo went to lunch. Quill kindly took the empty seat. But nobody could say what Tomas had asked for, except Bo, and Bo was eating soup.",
                    "dialogue": [("tomas", "那我的蜗牛呢？", "And my snail?")],
                    "shot": "The librarian sits behind the window and shrugs, the film maker stands before it; on the right the gatekeeper eats soup at a small table.",
                    "characters": ["quill", "tomas", "bo"],
                    "props": [],
                    "draw": [
                        HALL,
                        flat(500, 4, 296, 592, "#f3dfb8"),
                        path("M500 4 L500 596", width=6),
                        hole(190, "quill", "worry", "wide", "wide"),
                        counter((190,), right=360),
                        person("tomas", 395, 560, "worry", "wide", "hip", 1.4),
                        window(590, 80, 120, 110),
                        person("bo", 650, 520, "smile", "down", "hold", 1.35),
                        table(560, 420, 180, 110),
                        soup(640, 408),
                    ],
                },
            ],
        },
        {
            "title": "Three windows, one book",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "So the counter was built again, with three windows and one big book in the middle. Nobody behind the glass keeps anything in mind any more. A wish goes straight into the book.",
                    "dialogue": [("quill", "先写下来。", "First we write it down.")],
                    "shot": "A long counter with three windows, orange, blue and yellow; a big open book lies in the middle, the librarian points at it.",
                    "characters": ["bo", "quill", "pip"],
                    "props": ["ledger"],
                    "draw": [
                        HALL,
                        hole(150, "bo", "smile", "down", "down"),
                        hole(400, "quill", "smile", "hold", "down"),
                        hole(650, "pip", "smile", "down", "down"),
                        counter(THREE),
                        ledger(400, 330, 0.95),
                    ],
                },
                {
                    "narration": "A window does three small things. It looks if the wish makes sense, writes it down, and puts a ticket into the tray. Then it says thank you. The film is made somewhere else.",
                    "dialogue": [("bo", "收到，下一位！", "Got it. Next, please!")],
                    "shot": "The gatekeeper behind the orange window; a tray with tickets stands on the counter, the director turns away content with a slip in her hand.",
                    "characters": ["bo", "mara"],
                    "props": ["tray", "slip"],
                    "draw": [
                        HALL,
                        hole(230, "bo", "open", "down", "point"),
                        counter((230,), right=560),
                        ledger(110, 326, 0.6),
                        tray(420, 318, 3, 1.15),
                        person("mara", 640, 555, "smile", "reach", "hip", 1.55),
                        slip(520, 372, 6, 0.8),
                    ],
                },
                {
                    "narration": "In the morning Tomas asked at the orange window. In the afternoon he came to the yellow one, where nobody had ever seen him. The book was the same, so the answer was the same.",
                    "dialogue": [("tomas", "你认识我？", "You know me?")],
                    "shot": "The film maker stands surprised at the yellow window; the little runner behind it reads from the big book.",
                    "characters": ["pip", "tomas"],
                    "props": ["ledger"],
                    "draw": [
                        HALL,
                        hole(120),
                        hole(330),
                        hole(560, "pip", "smile", "down", "down"),
                        counter((120, 330, 560)),
                        ledger(560, 332, 0.8),
                        person("tomas", 300, 560, "open", "hip", "wide", 1.55),
                    ],
                },
            ],
        },
        {
            "title": "A good no",
            "prop": "fish",
            "panels": [
                {
                    "narration": "Sometimes the counter has to say no. Then it says what is wrong, short and plain, and every window says it in the same way. It never complains about the pipes behind the wall.",
                    "dialogue": [("bo", "纸可以，鱼不行。", "Paper, yes. Fish, no.")],
                    "shot": "The film maker holds a blue fish up to the window; the gatekeeper behind it raises a hand.",
                    "characters": ["bo", "tomas"],
                    "props": ["fish"],
                    "draw": [
                        HALL,
                        hole(230, "bo", "flat", "down", "up"),
                        counter((230,), right=450),
                        scrap(120, 306, -5, 0.8),
                        person("tomas", 610, 555, "smile", "reach", "hip", 1.55),
                        fish(462, 366, 0.95),
                    ],
                },
                {
                    "narration": "One day a sack came through the door that had no end. Nobody waited to see all of it. When the hall was half full, Bo said stop.",
                    "dialogue": [("mara", "剩下的还在外面。", "The rest is still outside.")],
                    "shot": "A huge sack pushes into the hall from the right; the gatekeeper stands before it with a raised hand, the director looks on.",
                    "characters": ["bo", "mara"],
                    "props": ["sack"],
                    "draw": [
                        HALL,
                        sack(),
                        person("bo", 290, 550, "flat", "hip", "up", 1.6),
                        person("mara", 110, 545, "open", "down", "chin", 1.45),
                    ],
                },
                {
                    "narration": "And whoever wants something shows the key of the house first. A name on a slip is only a name. The key is what opens the window.",
                    "dialogue": [("mara", "钥匙在这儿。", "Here is my key.")],
                    "shot": "The director holds up a golden key before the blue window; behind it the librarian nods.",
                    "characters": ["quill", "mara"],
                    "props": ["key"],
                    "draw": [
                        HALL,
                        hole(150),
                        hole(400, "quill", "smile", "down", "down"),
                        counter((150, 400), right=560),
                        slip(340, 312, -6, 0.6),
                        person("mara", 640, 555, "smile", "up", "hip", 1.55),
                        key(568, 196, 0.95),
                    ],
                },
            ],
        },
        {
            "title": "Closing time",
            "prop": "tray",
            "panels": [
                {
                    "narration": "In the evening the windows close, one after the other. No new wishes come in, but the tray is not empty yet. So the lamp stays on until the last ticket has been taken away.",
                    "dialogue": [("pip", "还有一张。", "One more.")],
                    "shot": "The hall in the evening; the orange and the yellow window are shuttered, a lamp shines over the tray, the little runner takes the last ticket.",
                    "characters": ["pip"],
                    "props": ["tray", "ticket"],
                    "draw": [
                        EVENING,
                        hole(150, dark=True),
                        hole(400, dark=True),
                        counter((150, 400, 650), shut=(0, 2)),
                        lamp(400, 70),
                        tray(400, 318, 0, 1.15),
                        person("pip", 560, 560, "smile", "reach", "hip", 1.55),
                        ticket(430, 372, (None, None, None), 0.62, -8),
                    ],
                },
                {
                    "narration": "The next morning there were four windows instead of three, because a holiday was coming. Nobody had to explain anything to the new one. It reads the same book.",
                    "dialogue": [("mara", "哪个窗口都行？", "Any window at all?")],
                    "shot": "The counter now has four windows, a purple one is new; the big book lies in the middle, the director looks along the row.",
                    "characters": ["bo", "quill", "pip", "mara"],
                    "props": ["ledger"],
                    "draw": [
                        HALL,
                        hole(110, "bo"),
                        hole(300, "quill"),
                        hole(500),
                        hole(690, "pip"),
                        counter((110, 300, 500, 690)),
                        ledger(210, 330, 0.7),
                        person("mara", 440, 575, "open", "hip", "wide", 1.45),
                    ],
                },
                {
                    "narration": "Programmers call this a stateless service. Every copy can answer everybody, because none of them keeps anything to itself. What matters is in the database, and slow work waits in a queue.",
                    "dialogue": [("quill", "哪个窗口都行。", "Any window will do.")],
                    "shot": "The three windows with the big book; the snail sits on the counter before the blue window and waits its turn.",
                    "characters": ["bo", "quill", "pip"],
                    "props": ["ledger", "snail"],
                    "draw": [
                        HALL,
                        hole(150, "bo"),
                        hole(400, "quill", "smile", "down", "down"),
                        hole(650, "pip"),
                        counter(THREE),
                        ledger(275, 330, 0.7),
                        snail(520, 306, 0.6),
                    ],
                },
            ],
        },
    ],
}
