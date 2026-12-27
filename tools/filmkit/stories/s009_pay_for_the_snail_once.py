from draw import (
    basket,
    board,
    camera,
    circle,
    crate,
    flat,
    lamp,
    ledger,
    path,
    person,
    rect,
    reel,
    room,
    scrap,
    shelf,
    snail,
    table,
    ticket,
    token,
    window,
)

WORKSHOP = room("#f0d9b0", "#a97a4e")
OFFICE = room("#e6d3e0", "#a98259")
HOUSE = room("#d9d2ea", "#8d8f9c")
YARD = room("#a9dcea", "#a9bf86")
NOBODY = (None, None, None)


def film_house(x: float = 40, y: float = 110, w: float = 330, wall: str = "#8d5a97") -> str:
    """The big film house from the street: a wide window under a sign with a camera's eye."""
    base = 460
    out = path(f"M{x - 16} {y} L{x + w / 2} {y - 70} L{x + w + 16} {y} Z", "#5f3d68", 6)
    out += rect(x, y, w, base - y, wall, 6)
    out += rect(x + w / 2 - 58, y + 16, 116, 50, "#fdf8ea", 5, 6)
    out += circle(x + w / 2, y + 41, 17, "#2f9bb3", 4) + circle(x + w / 2, y + 41, 6, "#1f1a17", 1)
    out += rect(x + 36, y + 92, w - 72, 150, "#3c3550", 6, 4)
    return out + rect(x + 18, y + 236, w - 36, 22, "#8a5a34", 5, 4)


def bridge() -> str:
    out = flat(0, 455, 800, 145, "#5aa9c4")
    out += path("M40 520 q30 -14 60 0 t60 0 M560 560 q30 -14 60 0 t60 0", width=4, stroke="#d5eef5")
    out += path("M3 470 Q400 350 797 470 L797 510 Q400 392 3 510 Z", "#b98a5a", 6)
    posts = " ".join(f"M{x} {y} L{x} {y - 74}" for x, y in ((90, 446), (250, 414), (550, 414), (710, 446)))
    return out + path(posts, width=10) + path("M3 398 Q400 278 797 398", width=9)


def sample(x: float, y: float, w: float, fill: str, parts: str = "") -> str:
    """A strip of film; the longer it is, the longer the scene."""
    holes = "".join(rect(x + at, y + top, 9, 8, "#fdf8ea", 1) for at in range(8, int(w) - 8, 20) for top in (5, 55))
    return rect(x, y, w, 68, "#1f1a17", 4, 4) + rect(x + 6, y + 18, w - 12, 32, fill, 2) + holes + parts


STORY = {
    "film": "009-pay-for-the-snail-once",
    "title": "Pay for the Snail Once",
    "logline": "A number blows off a bridge, and the studio learns how to ask twice and pay once.",
    "lesson": "Piece 9 of the AgentOS film studio: one gateway for every video provider, with submit, poll and fetch, a key that stays the same on every try, and an offline provider for tests.",
    "scenes": [
        {
            "title": "The house down the road",
            "prop": "camera",
            "panels": [
                {
                    "narration": "A snail in the rain needs a big camera, a big lamp and a lot of rain. The studio has none of these. So it sends each scene to a film house down the road.",
                    "dialogue": [("tomas", "他们连雨都有。", "They even have rain.")],
                    "shot": "The film maker stands beside a big film camera and a lamp in the film house; a snail sits on a low table in front of the lens.",
                    "characters": ["tomas"],
                    "props": ["camera", "snail"],
                    "draw": [
                        HOUSE,
                        lamp(420, 70),
                        camera(270, 545, 1.45),
                        table(420, 400, 200, 110),
                        snail(505, 360, 0.95),
                        person("tomas", 100, 565, "smile", "hip", "point", 1.55),
                        path(
                            "M470 150 l-8 26 M530 140 l-8 26 M590 160 l-8 26 M500 210 l-8 26 M560 216 l-8 26", width=4
                        ),
                    ],
                },
                {
                    "narration": "Pip hands in a ticket. It says what to film, how many seconds, and how wide. The house doesn't hand back a film. It hands back a number, because good rain takes time.",
                    "dialogue": [("pip", "只有一个号码？", "Only a number?")],
                    "shot": "Outside the film house, the little runner holds a round yellow token with a number; the ticket lies on the sill of the wide window.",
                    "characters": ["pip"],
                    "props": ["ticket", "token"],
                    "draw": [
                        YARD,
                        film_house(),
                        ticket(150, 292, NOBODY, 0.85, -8),
                        person("pip", 540, 565, "flat", "hip", "up", 1.65),
                        token(650, 262, 1.3),
                    ],
                },
            ],
        },
        {
            "title": "Is it ready?",
            "prop": "token",
            "panels": [
                {
                    "narration": "From then on Pip only asks. There are three answers: still filming, ready, or it went wrong, and why. Pip doesn't stand there and wait. There are other scenes to carry.",
                    "dialogue": [("pip", "好了没有？", "Is it ready?")],
                    "shot": "Three round lights over the window of the film house: yellow, green and red. The little runner looks up at them with the token in the hand.",
                    "characters": ["pip"],
                    "props": ["token"],
                    "draw": [
                        YARD,
                        film_house(60, 150, 330),
                        circle(140, 306, 28, "#e0a526", 5),
                        circle(225, 306, 28, "#4c8a55", 5),
                        circle(310, 306, 28, "#c23b30", 5),
                        path("M140 292 L140 306 L150 312", width=4),
                        path("M212 306 L222 317 L239 295", width=5),
                        path("M301 297 L319 315 M319 297 L301 315", width=5),
                        person("pip", 560, 565, "open", "reach", "hip", 1.65),
                        token(452, 344, 1.15),
                    ],
                },
                {
                    "narration": "When it is ready, Pip brings the reel home. A reel that breaks on the way goes into the basket at once. In the studio a scene is there, or it isn't. Nobody gets half a snail.",
                    "dialogue": [("mara", "半只蜗牛不算。", "Half a snail doesn't count.")],
                    "shot": "The little runner holds up a whole reel; the director points at the red basket with torn film in it.",
                    "characters": ["pip", "mara"],
                    "props": ["reel", "basket"],
                    "draw": [
                        WORKSHOP,
                        window(330, 90),
                        person("pip", 150, 565, "smile", "hip", "up", 1.6),
                        reel(258, 262, 0.95),
                        basket(420, 565, 1.6),
                        person("mara", 640, 565, "smile", "point", "hip", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "The number that flew away",
            "prop": "token",
            "panels": [
                {
                    "narration": "On a windy Tuesday the number flew off the bridge. Was the house filming already? It might be. It might not. A new order could mean two snails, and two bills.",
                    "dialogue": [("pip", "我的号码！", "My number!")],
                    "shot": "The little runner on a bridge throws up its arms; the yellow token flies away over the water.",
                    "characters": ["pip"],
                    "props": ["token"],
                    "draw": [
                        flat(0, 0, 800, 455, "#cfdfe6"),
                        path(
                            "M60 90 q60 -30 110 0 t110 0 M90 150 q50 -24 90 0 t90 0 M520 190 q50 -24 90 0 t90 0",
                            width=5,
                            stroke="#8397a6",
                        ),
                        bridge(),
                        person("pip", 360, 402, "open", "wide", "up", 1.35),
                        token(610, 130, 1.4, 24),
                        path("M480 210 q40 -50 90 -62", width=4),
                    ],
                },
                {
                    "narration": "So Pip goes back with the very same ticket. Every ticket has a long name in its corner, made from the film, the scene and the words. The same scene always has the same name.",
                    "dialogue": [("bo", "同一张票，同一个名字。", "Same ticket, same name.")],
                    "shot": "The gatekeeper points at a big ticket on the wall; a coloured stripe in its corner is its name. The little runner holds the same ticket, small.",
                    "characters": ["bo", "pip"],
                    "props": ["ticket"],
                    "draw": [
                        OFFICE,
                        ticket(260, 230, NOBODY, 2.2, 0, "big-ticket"),
                        path("M176 338 L344 338", width=16, stroke="#2f9bb3"),
                        path(
                            "M200 330 L200 346 M224 330 L224 346 M236 330 L236 346 M270 330 L270 346 M300 330 L300 346 M318 330 L318 346",
                            width=5,
                        ),
                        person("bo", 480, 565, "flat", "point", "hip", 1.5),
                        person("pip", 660, 570, "smile", "reach", "hip", 1.4),
                        ticket(576, 396, NOBODY, 0.6, 6),
                    ],
                },
                {
                    "narration": "A good house looks in its book. This name is here already: the same snail, the same number, one bill. Asking again was free. That is the best thing a name can do.",
                    "dialogue": [("tomas", "一只蜗牛，一张账单。", "One snail, one bill.")],
                    "shot": "The film maker stands behind an open ledger on a table; the ticket and the yellow token lie beside it.",
                    "characters": ["tomas"],
                    "props": ["ledger", "ticket", "token"],
                    "draw": [
                        HOUSE,
                        shelf(540, 70, 200, 2),
                        person("tomas", 300, 540, "smile", "reach", "point", 1.6),
                        table(60, 420, 640, 110),
                        ledger(410, 366, 1.05),
                        ticket(170, 364, NOBODY, 0.8, -10),
                        token(590, 386, 1.2),
                    ],
                },
                {
                    "narration": "Not every house keeps such a book. So Mara has one of her own. The moment a number arrives, she writes it down, before anybody takes another step.",
                    "dialogue": [("mara", "先写，再走。", "First write, then walk.")],
                    "shot": "The director holds the token over her open ledger; the little runner waits on one side with a hand on the hip.",
                    "characters": ["mara", "pip"],
                    "props": ["ledger", "token"],
                    "draw": [
                        OFFICE,
                        window(60, 80),
                        person("mara", 330, 540, "smile", "hip", "reach", 1.6),
                        table(230, 420, 340, 110),
                        ledger(420, 368, 1.05),
                        token(490, 312, 1.1),
                        person("pip", 675, 565, "flat", "hip", "down", 1.5),
                    ],
                },
            ],
        },
        {
            "title": "Any house will do",
            "prop": "camera",
            "panels": [
                {
                    "narration": "Some houses sell only four, six or eight seconds. A scene of five costs six. Bo reckons with six before anybody says yes, so the bill is never a surprise.",
                    "dialogue": [("bo", "五秒，付六秒。", "Five seconds, pay for six.")],
                    "shot": "Three strips of film, short, middle and long, hang on the wall; the gatekeeper points at the middle one.",
                    "characters": ["bo"],
                    "props": ["board"],
                    "draw": [
                        OFFICE,
                        sample(50, 90, 200, "#a9dcea"),
                        sample(50, 200, 300, "#e0a526"),
                        sample(50, 310, 400, "#a9dcea"),
                        path("M362 234 L392 234 M374 222 L362 234 L374 246", width=6, stroke="#c23b30"),
                        board(700, 190, (None, True, None, None), 0.95),
                        person("bo", 540, 565, "smile", "point", "hip", 1.6),
                    ],
                },
                {
                    "narration": "Sometimes a house says no to a scene. Pip doesn't ask again, because a no stays a no. The words go back to Mara, who writes them differently or picks another house.",
                    "dialogue": [("mara", "那我换个说法。", "Then I'll say it differently.")],
                    "shot": "The director looks at a ticket with a red cross, a hand at the chin; a crumpled scrap lies on the table.",
                    "characters": ["mara", "pip"],
                    "props": ["ticket", "scrap"],
                    "draw": [
                        OFFICE,
                        window(560, 80),
                        table(60, 420, 300, 110),
                        scrap(150, 396, -10, 0.95),
                        person("pip", 440, 565, "sad", "reach", "hip", 1.5),
                        ticket(346, 344, (True, False, None), 0.95, -6),
                        person("mara", 650, 565, "flat", "chin", "hip", 1.6),
                    ],
                },
                {
                    "narration": "For practice there is a house made of cardboard. It has the same window and gives the same numbers. It can be busy, or lose an answer, whenever somebody wants to see what happens then.",
                    "dialogue": [("tomas", "纸板也会忙？", "Can cardboard be busy?")],
                    "shot": "On the workbench stands a little cardboard house with the same sign and window; the film maker bends his head over it.",
                    "characters": ["tomas"],
                    "props": ["token"],
                    "draw": [
                        WORKSHOP,
                        window(610, 80),
                        table(60, 420, 440, 110),
                        path("M130 250 L250 180 L370 250 Z", "#c08a5a", 5),
                        rect(142, 250, 216, 170, "#d9b98a", 5),
                        rect(212, 262, 76, 32, "#fdf8ea", 4, 4),
                        circle(250, 278, 10, "#2f9bb3", 3),
                        circle(250, 278, 3, "#1f1a17", 1),
                        rect(170, 306, 160, 74, "#3c3550", 4),
                        rect(158, 376, 184, 14, "#8a5a34", 4),
                        token(420, 398, 0.9),
                        person("tomas", 610, 565, "open", "point", "chin", 1.6),
                    ],
                },
                {
                    "narration": "Programmers call the window a gateway, and the long name an idempotency key. It is a hard word for a kind promise: ask as often as you must, and pay once.",
                    "dialogue": [("pip", "这个词，我也只学一次。", "I'll learn that word once, too.")],
                    "shot": "The studio with crates on a shelf; the little runner lifts a reel in joy, a snail sits on the table beside the ticket.",
                    "characters": ["pip"],
                    "props": ["reel", "snail", "ticket"],
                    "draw": [
                        WORKSHOP,
                        window(60, 80),
                        table(380, 410, 360, 120),
                        snail(490, 370, 1),
                        ticket(664, 354, (True, True, True), 0.85, 8),
                        crate(330, 575, 2, 0.8),
                        person("pip", 180, 565, "smile", "hip", "up", 1.65),
                        reel(292, 252, 0.95),
                    ],
                },
            ],
        },
    ],
}
