from draw import (
    circle,
    ellipse,
    flat,
    group,
    lamp,
    path,
    person,
    rect,
    room,
    scrap,
    screen,
    snail,
    table,
    ticket,
    typewriter,
    window,
)

HALL = room("#ecd9c0", "#9c7350")
DARK = room("#39415c", "#3a3340")
OFFICE = room("#f6e0b5", "#b98a5a")
SIGNS = {
    "look": path("M-20 -9 Q-10 -15 0 -8 Q10 -15 20 -9 L20 10 Q10 4 0 11 Q-10 4 -20 10 Z M0 -8 L0 11", "#fff6dc", 3),
    "write": path("M-14 12 L-10 0 L10 -14 L16 -7 L-3 9 Z", "#e0a526", 3),
    "check": path("M-14 0 L-4 11 L15 -12", width=6, stroke="#2f8f5b"),
    "ask": path("M-9 14 L-9 -14 M-9 0 L9 0 L9 14 M-9 14 L-9 0", width=5),
    "film": circle(0, 0, 13, "#8397a6", 3) + circle(0, -6, 3, "#2b2320", 1) + circle(-5, 5, 3, "#2b2320", 1),
}
COLOURS = {"look": "#4c8a55", "write": "#d8662f", "check": "#2f9bb3", "ask": "#e0a526", "film": "#8d5a97"}


def door(sign: str, x: float, y: float = 455, scale: float = 1, dark: bool = False, open_: bool = False) -> str:
    """A door that stands on y, with its sign above it."""
    colour = "#4b5270" if dark else COLOURS[sign]
    leaf = (
        rect(-42, -190, 84, 190, "#2b2320", 5) + path("M-42 -190 L-78 -172 L-78 16 L-42 0 Z", colour, 5)
        if open_
        else rect(-42, -190, 84, 190, colour, 5)
        + rect(-28, -172, 56, 66, "none", 3, 3)
        + rect(-28, -92, 56, 72, "none", 3, 3)
        + circle(28, -92, 5, "#f6e7a8", 3)
    )
    plate = rect(-28, -240, 56, 40, "#69708c" if dark else "#fdf8ea", 4, 6)
    return group(f"prop:door-{sign}", x, y, [leaf, plate, group("sign", 0, -220, [SIGNS[sign]])], scale)


def chair(x: float, y: float, scale: float = 1) -> str:
    legs = path("M-34 -58 L-38 0 M34 -58 L38 0", width=11) + path(
        "M-34 -58 L-38 0 M34 -58 L38 0", width=5, stroke="#c23b30"
    )
    return group(
        "prop:chair",
        x,
        y,
        [rect(-36, -150, 72, 84, "#c23b30", 5, 8), legs, rect(-44, -70, 88, 18, "#c23b30", 5, 6)],
        scale,
    )


STORY = {
    "film": "006-the-chair-by-the-last-door",
    "title": "The Chair by the Last Door",
    "logline": "Five doors, a stamp behind each one, and a chair where a ticket can wait for days.",
    "lesson": "Piece 6 of the AgentOS film studio: a workflow drawn in advance, a checkpoint after every step, and a stop where a person decides.",
    "scenes": [
        {
            "title": "Five doors",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "The studio has a corridor with five doors. Behind the first, things are looked up. Behind the second, the script is written. Then it is checked, then a person is asked, and behind the last one the film is made.",
                    "dialogue": [("pip", "永远按这个顺序。", "Always in this order.")],
                    "shot": "A long corridor with five coloured doors, a sign over each; the little runner stands at the left with a ticket.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        door("look", 215),
                        door("write", 345),
                        door("check", 475),
                        door("ask", 605),
                        door("film", 735),
                        person("pip", 85, 545, "smile", "down", "reach", 1.45),
                        ticket(196, 372, (None, None, None), 0.7, 5),
                    ],
                },
                {
                    "narration": "Nobody has to know the whole way by heart. At each door Pip asks only two things: what is done, and which door comes next? One door can even send you back.",
                    "dialogue": [("tomas", "又要重写？", "Back to writing? Again?")],
                    "shot": "The film maker stands worried between the orange and the blue door; an arrow on the floor leads from the blue door back to the orange one.",
                    "characters": ["pip", "tomas"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        door("write", 250, scale=1.15),
                        door("check", 560, scale=1.15),
                        path(
                            "M560 478 Q405 560 262 484 M262 484 L290 482 M262 484 L278 508", width=7, stroke="#fdf8ea"
                        ),
                        person("tomas", 405, 535, "worry", "chin", "down", 1.45),
                        person("pip", 700, 545, "smile", "reach", "down", 1.45),
                        ticket(594, 380, (True, None, None), 0.7, -5),
                    ],
                },
            ],
        },
        {
            "title": "A stamp behind every door",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "Behind every door, Pip gets a mark on the ticket. It comes only when the work in that room is finished, and never before.",
                    "dialogue": [("pip", "有记号，就是做完了。", "Marked means done.")],
                    "shot": "The writing room; the typewriter stands on a table with a finished page, the little runner holds up the ticket with two green ticks.",
                    "characters": ["pip"],
                    "props": ["ticket", "typewriter", "scrap"],
                    "draw": [
                        OFFICE,
                        window(70, 80),
                        table(60, 410, 330),
                        typewriter(170, 362, 0.95),
                        scrap(310, 372, -4, 1.1),
                        person("pip", 520, 545, "smile", "down", "reach", 1.6),
                        ticket(664, 335, (True, True, None), 1.05, 4),
                    ],
                },
                {
                    "narration": "On Tuesday the lights went out. When they came back, Pip had forgotten the whole morning: the doors, the rooms, and even the snail.",
                    "dialogue": [("pip", "我刚才在哪儿？", "Where was I?")],
                    "shot": "The corridor is dark and blue, the doors have lost their colours; the little runner scratches his chin, the ticket lies on the floor.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        DARK,
                        door("write", 140, dark=True),
                        door("check", 300, dark=True),
                        door("ask", 640, dark=True),
                        lamp(470, 90),
                        ellipse(470, 545, 150, 30, "#5b5a72", 0),
                        person("pip", 450, 545, "worry", "hip", "chin", 1.6),
                        ticket(620, 535, (True, True, None), 0.75, 76),
                    ],
                },
                {
                    "narration": "But the ticket had not forgotten. Two marks meant that two rooms were done, and so the third door was next. Nothing had to be written twice.",
                    "dialogue": [("pip", "第三扇门！", "Door number three!")],
                    "shot": "The lights are on again; the little runner points at the open blue door and holds the ticket with two ticks.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        door("look", 90),
                        door("write", 230),
                        door("check", 640, 470, 1.25, open_=True),
                        person("pip", 420, 545, "open", "reach", "point", 1.6),
                        ticket(276, 352, (True, True, None), 0.95, -6),
                    ],
                },
            ],
        },
        {
            "title": "The chair",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "Before the last door stands a red chair. Here the ticket waits until a person says yes. That may take an hour, or three days. Nobody has to stand beside it.",
                    "dialogue": [("bo", "一点也不急。", "No hurry at all.")],
                    "shot": "A quiet corridor at night; the ticket lies on a red chair before the purple door, the gatekeeper walks past.",
                    "characters": ["bo"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        window(60, 90, night=True),
                        door("film", 660, 470, 1.25),
                        chair(470, 545, 1.3),
                        ticket(470, 408, (True, True, True), 0.8, 4),
                        person("bo", 240, 545, "smile", "hip", "down", 1.55),
                    ],
                },
                {
                    "narration": "Mara came on Thursday, read the script in peace, and wanted one change. So the ticket went back to the writing room, was checked once more, and then lay on the chair again.",
                    "dialogue": [("mara", "再加一句，谢谢。", "One more line, please.")],
                    "shot": "The director stands by the red chair, holds the script and points back at the orange door; the little runner takes the ticket.",
                    "characters": ["mara", "pip"],
                    "props": ["ticket", "scrap"],
                    "draw": [
                        HALL,
                        door("write", 120, 470, 1.2, open_=True),
                        chair(690, 540, 1.25),
                        person("mara", 540, 545, "smile", "point", "hold", 1.55),
                        scrap(565, 362, 6, 0.95),
                        person("pip", 290, 545, "smile", "down", "reach", 1.5),
                        ticket(412, 385, (True, None, None), 0.75, 8),
                    ],
                },
            ],
        },
        {
            "title": "Two at the door",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "At last Mara said yes, and to be sure she said it twice. So Pip and Tomas both came running for one ticket. Only one of them may take it. The other one sees the mark and goes home.",
                    "dialogue": [("tomas", "已经好了？太好了。", "Already done? Lovely.")],
                    "shot": "The little runner and the film maker meet at the chair; the little runner has the ticket already, the film maker spreads his arms.",
                    "characters": ["pip", "tomas"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        door("film", 110, 470, 1.2),
                        chair(420, 540, 1.2),
                        person("pip", 270, 545, "smile", "down", "reach", 1.55),
                        ticket(400, 352, (True, True, True), 0.85, 6),
                        person("tomas", 610, 540, "open", "wide", "wide", 1.55),
                    ],
                },
                {
                    "narration": "So the snail crossed the road, after one dark morning, one new line and one long wait. No room had done its work twice for nothing.",
                    "dialogue": [("mara", "那把椅子值得。", "Worth the chair.")],
                    "shot": "The cinema; the snail crosses a road on the screen, the director and the gatekeeper watch.",
                    "characters": ["mara", "bo"],
                    "props": ["snail"],
                    "draw": [
                        flat(0, 0, 800, 600, "#4d3f63"),
                        screen(240, 60, 330, 205),
                        flat(246, 196, 318, 60, "#8397a6"),
                        path(
                            "M262 226 L300 226 M330 226 L368 226 M398 226 L436 226 M466 226 L504 226",
                            width=6,
                            stroke="#fdf8ea",
                        ),
                        snail(400, 190, 0.9),
                        person("mara", 160, 555, "smile", "down", "hip", 1.4),
                        person("bo", 645, 555, "smile", "hip", "down", 1.4),
                    ],
                },
                {
                    "narration": "Programmers call this a workflow with checkpoints. The steps are drawn before anybody starts, every finished step is written down, and at one point the machine stops and waits for a person.",
                    "dialogue": [("pip", "我很会等。", "I am good at waiting.")],
                    "shot": "The corridor; the little runner stands beside the red chair, on which a new ticket lies.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        HALL,
                        door("check", 110),
                        door("ask", 250),
                        door("film", 690),
                        chair(530, 540, 1.3),
                        ticket(530, 402, (True, True, True), 0.8, -4),
                        person("pip", 385, 545, "smile", "hip", "down", 1.6),
                    ],
                },
            ],
        },
    ],
}
