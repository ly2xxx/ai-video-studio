from draw import (
    board,
    circle,
    flat,
    lamp,
    path,
    person,
    rect,
    reel,
    room,
    screen,
    snail,
    table,
    ticket,
    window,
)

GATE = rect(600, 120, 150, 335, "#7a4f35", 6) + rect(618, 145, 114, 130, "#8f6144", 4) + circle(622, 320, 8, "#e0a526")
RAIN = "".join(
    path(f"M{x} {y} l-8 18", width=3, stroke="#4f7fa3")
    for x, y in ((82, 98), (112, 120), (150, 96), (178, 128), (96, 160), (134, 170), (170, 180))
)
SUNNY = room("#e9d3c0", "#8f7358") + GATE + window(60, 80, 140, 130) + circle(172, 108, 14, "#f2c230", 3)
RAINY = room("#c9c6c4", "#7d6b5a") + GATE + window(60, 80, 140, 130) + rect(63, 83, 134, 124, "#8fa6b5", 0) + RAIN
OFFICE = room("#f6e0b5", "#b98a5a") + window(60, 90) + lamp(400, 50)
EVENING = room("#5b6a94", "#4b4560") + GATE + window(60, 80, night=True)


STORY = {
    "film": "003-four-rules-on-the-wall",
    "title": "Four Rules on the Wall",
    "logline": "The gatekeeper decides by the weather, until four rules on the wall decide instead.",
    "lesson": "Piece 3 of the AgentOS film studio: a policy engine that reads its rules from a file.",
    "scenes": [
        {
            "title": "It depends on the weather",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "Nobody got a camera without asking Bo. On sunny days Bo said yes, and on rainy days Bo said no. This Monday it rained.",
                    "dialogue": [("bo", "不行。", "No.")],
                    "shot": "A rainy day by the studio door; the gatekeeper stops the film maker, who holds out a ticket.",
                    "characters": ["tomas", "bo"],
                    "props": ["ticket"],
                    "draw": [
                        RAINY,
                        person("bo", 510, 530, "flat", "wide", "hip"),
                        person("tomas", 215, 535, "sad", "down", "reach"),
                        ticket(345, 345, (None, None, None), 0.7, 6),
                    ],
                },
                {
                    "narration": "On Tuesday Tomas brought the same film and the same ticket. Nothing about it was new. But the sun was out.",
                    "dialogue": [("bo", "当然可以！", "Of course!")],
                    "shot": "A sunny day by the same door; the gatekeeper smiles and waves the puzzled film maker in.",
                    "characters": ["tomas", "bo"],
                    "props": ["ticket"],
                    "draw": [
                        SUNNY,
                        person("bo", 490, 530, "smile", "hip", "point"),
                        person("tomas", 225, 535, "flat", "chin", "hold"),
                        ticket(275, 330, (None, None, None), 0.6, 6),
                    ],
                },
            ],
        },
        {
            "title": "The board",
            "prop": "board",
            "panels": [
                {
                    "narration": "Mara did not want to look out of the window before every film. So Bo wrote down what a yes needs, and hung it where everybody could read it.",
                    "dialogue": [("mara", "这样大家都看得懂。", "Now everybody can read it.")],
                    "shot": "The office; the gatekeeper hangs up a board with four rules while the director watches.",
                    "characters": ["bo", "mara"],
                    "props": ["board"],
                    "draw": [
                        OFFICE,
                        board(400, 250, scale=1.2),
                        person("bo", 225, 530, "smile", "hip", "up"),
                        person("mara", 610, 530, "smile", "chin", "hip"),
                    ],
                },
                {
                    "narration": "There were four rules. Not too many scenes. Not too much money. Only a little money when nobody has signed. And some words stay outside.",
                    "dialogue": [("bo", "就这四条。", "Just these four.")],
                    "shot": "The board from close by, with a small picture for each of its four rules, and the gatekeeper beside it.",
                    "characters": ["bo"],
                    "props": ["board"],
                    "draw": [
                        flat(0, 0, 800, 600, "#f6e0b5"),
                        flat(0, 520, 800, 80, "#b98a5a"),
                        path("M0 520 L800 520", width=5),
                        board(510, 290, scale=2.05),
                        person("bo", 180, 570, "smile", "hip", "point", 1.9),
                    ],
                },
            ],
        },
        {
            "title": "All of it at once",
            "prop": "board",
            "panels": [
                {
                    "narration": "Tomas brought thirteen scenes, and twelve was the most. He went home and cut one. Now the film cost too much. He went home again.",
                    "dialogue": [("tomas", "你为什么不早说？", "Why did you not say so before?")],
                    "shot": "By the door; the tired film maker carries a pile of reels and the gatekeeper points at the board.",
                    "characters": ["tomas", "bo"],
                    "props": ["board", "reel"],
                    "draw": [
                        SUNNY,
                        board(400, 215, (True, False, None, None), 0.95),
                        person("tomas", 200, 535, "open", "hold", "hold"),
                        reel(200, 380, 0.75),
                        person("bo", 560, 535, "flat", "up", "hip"),
                    ],
                },
                {
                    "narration": "That was a fair question. From then on Bo read the whole board every time, and told people everything that was wrong in one go.",
                    "dialogue": [("bo", "一共三个问题。", "Three problems in all.")],
                    "shot": "The gatekeeper holds up three marks on the board at once; the film maker writes them down.",
                    "characters": ["bo", "tomas"],
                    "props": ["board"],
                    "draw": [
                        OFFICE,
                        board(400, 255, (False, False, True, False), 1.2),
                        person("bo", 610, 530, "smile", "point", "hip"),
                        person("tomas", 200, 535, "smile", "hold", "hold"),
                        rect(176, 332, 48, 60, "#fff6dc", 4, 4),
                        path("M184 348 L214 348 M184 362 L214 362 M184 376 L206 376", width=3, stroke="#8a8577"),
                    ],
                },
                {
                    "narration": "One day a rude word stopped the snail film. It was not really there. Four of its letters stood in the middle of the snail's name, Gregore. Since then Bo looks for whole words.",
                    "dialogue": [("mara", "那是它的名字！", "That is his name!")],
                    "shot": "The director defends an offended snail on a table; the gatekeeper hides behind one hand.",
                    "characters": ["mara", "bo"],
                    "props": ["snail"],
                    "draw": [
                        SUNNY,
                        person("mara", 175, 535, "open", "hip", "reach"),
                        table(290, 410, 210),
                        snail(390, 370, 1.05),
                        person("bo", 580, 535, "worry", "chin", "down"),
                    ],
                },
            ],
        },
        {
            "title": "One number",
            "prop": "board",
            "panels": [
                {
                    "narration": "One evening there was nobody at the door. Pip could have rolled straight in. But no answer is not a yes. So Pip stood still and waited.",
                    "dialogue": [("pip", "我等着。", "I will wait.")],
                    "shot": "Evening by the studio door; the little runner waits alone beside an empty chair with a ticket.",
                    "characters": ["pip"],
                    "props": ["ticket"],
                    "draw": [
                        EVENING,
                        rect(448, 360, 12, 160, "#8a5a34", 4),
                        rect(526, 446, 12, 74, "#8a5a34", 4),
                        rect(444, 434, 98, 14, "#8a5a34", 4),
                        person("pip", 270, 535, "flat", "down", "hold", 1.45),
                        ticket(305, 350, (True, True, True), 0.55, 8),
                    ],
                },
                {
                    "narration": "In spring the studio had more money to spend. Nobody built a new door, and nobody sent Bo to school. Mara changed one number on the board.",
                    "dialogue": [("mara", "好了。", "Done.")],
                    "shot": "The office; the director writes on the board with a pencil and the gatekeeper nods.",
                    "characters": ["mara", "bo"],
                    "props": ["board"],
                    "draw": [
                        OFFICE,
                        board(425, 330, scale=1.2),
                        person("mara", 230, 530, "smile", "hip", "point"),
                        path("M352 303 l22 -2", width=9, stroke="#d8662f"),
                        person("bo", 630, 530, "smile", "hip", "down"),
                    ],
                },
                {
                    "narration": "Programmers call the board a policy, and Bo's work a policy engine. It says no before a camera runs. So a no costs nothing, whatever the weather.",
                    "dialogue": [("bo", "下雨也一样。", "Even in the rain.")],
                    "shot": "The cinema; the gatekeeper stands under an umbrella between the film maker and the director, below the snail on the screen.",
                    "characters": ["bo", "tomas", "mara"],
                    "props": ["snail"],
                    "draw": [
                        flat(0, 0, 800, 600, "#4b4166"),
                        screen(220, 30, 360, 190),
                        path("M232 176 L568 176", width=6, stroke="#8a8577"),
                        snail(395, 134, 0.95),
                        person("tomas", 160, 545, "smile", "hip", "down", 1.3),
                        person("mara", 640, 545, "smile", "down", "hip", 1.3),
                        path("M441 326 L441 240", width=6),
                        path(
                            "M341 296 Q441 176 541 296 Q508 280 475 296 Q441 280 407 296 Q374 280 341 296 Z",
                            "#c23b30",
                            5,
                        ),
                        person("bo", 390, 565, "smile", "down", "up", 1.1),
                    ],
                },
            ],
        },
    ],
}
