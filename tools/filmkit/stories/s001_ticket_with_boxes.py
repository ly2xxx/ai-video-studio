from draw import (
    circle,
    flat,
    lamp,
    path,
    person,
    reel,
    room,
    scrap,
    screen,
    shelf,
    snail,
    table,
    ticket,
    window,
)

UP = room("#f6e0b5", "#b98a5a") + window(60, 90) + lamp(400, 60)
DOWN = room("#cfdccb", "#8c7a63") + shelf(40, 90, 190) + lamp(520, 60)
NIGHT = (
    room("#5b6a94", "#4b4560")
    + window(80, 80, night=True)
    + lamp(470, 90)
    + path("M430 122 L300 455 L640 455 L510 122 Z", "#8d8f8f", 0, "none")
)
SEATS = "".join(
    path(f"M{x} 600 L{x} 530 Q{x + 45} 505 {x + 90} 530 L{x + 90} 600 Z", "#a13d3d", 5)
    for x in (40, 150, 260, 370, 480)
)

STORY = {
    "film": "001-ticket-with-boxes",
    "title": "The Ticket with Boxes",
    "logline": "A robot runner learns why soft words make the wrong film, and draws a ticket that checks every box.",
    "lesson": "Piece 1 of the AgentOS film studio: typed domain objects with Pydantic.",
    "scenes": [
        {
            "title": "Wishes on scraps",
            "prop": "scrap",
            "panels": [
                {
                    "narration": "At the Lantern Street film studio, every new film began as a wish on a scrap of paper. Mara the director wished out loud, and Pip the robot carried the scraps downstairs.",
                    "dialogue": [("mara", "我要一部蜗牛电影！不要太长。", "I want a snail film! Not too long.")],
                    "shot": "Wide view of a sunny office; the director holds up a scrap of paper and the runner reaches for it.",
                    "characters": ["mara", "pip"],
                    "props": ["scrap"],
                    "draw": [
                        UP,
                        table(470, 370, 270),
                        person("mara", 300, 530, "open", "hip", "reach"),
                        scrap(445, 352, -8, 1.1),
                        person("pip", 590, 535, "smile", "reach", "down", 1.25),
                    ],
                },
                {
                    "narration": "Downstairs, Tomas turned the scrap one way, and then the other. How long was not too long? And which snail?",
                    "dialogue": [("tomas", "“不太长”是几秒？", "How many seconds is not too long?")],
                    "shot": "The workshop; the film maker studies the scrap while the runner waits beside a table.",
                    "characters": ["tomas", "pip"],
                    "props": ["scrap", "reel"],
                    "draw": [
                        DOWN,
                        person("tomas", 330, 530, "worry", "hold", "chin"),
                        scrap(300, 348, 168, 1.05),
                        table(470, 380, 290),
                        reel(690, 335, 0.85),
                        person("pip", 570, 540, "flat", "down", "down", 1.2),
                    ],
                },
            ],
        },
        {
            "title": "The one-hour snail",
            "prop": "reel",
            "panels": [
                {
                    "narration": "So Tomas guessed. He guessed one hour. By the middle of the film, even the snail was asleep.",
                    "shot": "A dark cinema; a very long road on the screen and the film maker proud beside it.",
                    "characters": ["tomas"],
                    "props": ["snail", "reel"],
                    "draw": [
                        flat(0, 0, 800, 600, "#39324a"),
                        screen(170, 60, 420, 270),
                        path("M185 270 Q380 230 575 270", width=6, stroke="#8a8577"),
                        snail(330, 225, 0.8),
                        path("M420 130 l22 0 l-22 24 l22 0 M462 96 l16 0 l-16 18 l16 0", width=5),
                        SEATS,
                        person("tomas", 695, 560, "smile", "point", "down", 1.35),
                    ],
                },
                {
                    "narration": "Nobody had lied, and nobody had been lazy. The words were just too soft to build on.",
                    "dialogue": [
                        ("mara", "这不是我要的。", "This is not what I meant."),
                        ("pip", "这些话没有形状。", "These words have no shape."),
                    ],
                    "shot": "The office; the director and the runner stand among scraps of paper on the floor.",
                    "characters": ["mara", "pip"],
                    "props": ["scrap"],
                    "draw": [
                        UP,
                        person("mara", 270, 525, "sad", "hip", "chin"),
                        person("pip", 540, 530, "worry", "wide", "wide", 1.25),
                        scrap(130, 540, 14, 1, "scrap"),
                        scrap(410, 560, -22, 0.9, "scrap-two"),
                        scrap(690, 545, 30, 1, "scrap-three"),
                    ],
                },
            ],
        },
        {
            "title": "Pip draws a ticket",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "That night Pip drew a ticket with boxes. One for the film's name. One for the seconds, and it took only a number. One for everybody in the scene.",
                    "shot": "Night; the runner works under a lamp at a table with a large ticket.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        NIGHT,
                        person("pip", 330, 520, "smile", "down", "reach", 1.35),
                        table(250, 400, 420),
                        ticket(510, 318, (None, None, None), 1.2, 4),
                    ],
                },
                {
                    "narration": "In the morning, Mara wrote long-ish in the box for the seconds. The ticket shook its corner, and would not take it.",
                    "dialogue": [
                        ("mara", "它不收！", "It will not take it!"),
                        ("pip", "它要一个数字。", "It wants a number."),
                    ],
                    "shot": "The office; a big ticket with a red cross stands between the director and the runner.",
                    "characters": ["mara", "pip"],
                    "props": ["ticket"],
                    "draw": [
                        UP,
                        person("mara", 190, 530, "open", "hip", "reach"),
                        ticket(405, 330, (True, False, None), 1.9, -4),
                        person("pip", 640, 535, "smile", "reach", "down", 1.3),
                    ],
                },
                {
                    "narration": "Mara thought about it properly, perhaps for the first time. Then she wrote eight, and the ticket rang like a small bell.",
                    "dialogue": [("mara", "八秒。", "Eight seconds.")],
                    "shot": "Close on the director beside the ticket, all its boxes ticked.",
                    "characters": ["mara"],
                    "props": ["ticket"],
                    "draw": [
                        UP,
                        person("mara", 260, 590, "smile", "chin", "reach", 1.85),
                        ticket(545, 330, (True, True, True), 2.2, 3),
                        path("M690 170 l26 -22 M704 214 l36 -6 M668 140 l8 -34", width=6, stroke="#e0a526"),
                    ],
                },
            ],
        },
        {
            "title": "Eight seconds, one snail",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "Downstairs, Tomas read the ticket once. Eight seconds, one snail, one road. This time there was nothing to wonder about.",
                    "dialogue": [("tomas", "现在我知道该做什么了。", "Now I know what to make.")],
                    "shot": "The workshop; the film maker holds the ticket and the runner points at a reel.",
                    "characters": ["tomas", "pip"],
                    "props": ["ticket", "reel"],
                    "draw": [
                        DOWN,
                        person("tomas", 320, 530, "smile", "hip", "reach"),
                        ticket(462, 330, (True, True, True), 0.95, 5),
                        table(560, 390, 220),
                        reel(735, 345, 0.8),
                        person("pip", 625, 545, "smile", "up", "down", 1.2),
                    ],
                },
                {
                    "narration": "Programmers call such a ticket a typed object, and Pydantic is the clerk that checks its boxes. It says no early, while a mistake is still only ink.",
                    "dialogue": [("pip", "早一点说“不”，大家都省力。", "An early no saves everybody work.")],
                    "shot": "The cinema; everyone watches a wide-awake snail on the screen.",
                    "characters": ["mara", "pip", "tomas"],
                    "props": ["snail"],
                    "draw": [
                        flat(0, 0, 800, 600, "#4b4166"),
                        screen(220, 50, 360, 230),
                        path("M232 232 L568 232", width=6, stroke="#8a8577"),
                        snail(395, 190, 0.95),
                        circle(530, 95, 18, "#f2c230"),
                        person("mara", 170, 545, "smile", "down", "up", 1.3),
                        person("pip", 400, 560, "open", "up", "up", 1.15),
                        person("tomas", 630, 545, "smile", "hip", "down", 1.3),
                    ],
                },
            ],
        },
    ],
}
