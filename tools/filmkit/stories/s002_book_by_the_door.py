from draw import circle, flat, lamp, ledger, path, person, reel, rect, room, screen, shelf, snail, table, window

OFFICE = room("#f6e0b5", "#b98a5a") + window(60, 90) + lamp(400, 60)
WORKSHOP = room("#cfdccb", "#8c7a63") + shelf(40, 90, 190) + lamp(520, 60)
DOOR = (
    room("#e9d3c0", "#8f7358")
    + rect(585, 120, 165, 335, "#7a4f35", 6)
    + rect(605, 145, 125, 130, "#8f6144", 4)
    + circle(610, 320, 8, "#e0a526")
    + lamp(300, 60)
)
NIGHT_DOOR = (
    room("#5b6a94", "#4b4560")
    + rect(585, 120, 165, 335, "#4a3a44", 6)
    + rect(605, 145, 125, 130, "#574651", 4)
    + circle(610, 320, 8, "#e0a526")
    + window(80, 80, night=True)
)

STORY = {
    "film": "002-book-by-the-door",
    "title": "The Book by the Door",
    "logline": "A film stops and nobody knows why, until the gatekeeper puts a book by the door that only ever grows.",
    "lesson": "Piece 2 of the AgentOS film studio: a run store on Postgres, with an audit trail.",
    "scenes": [
        {
            "title": "Nobody stopped it",
            "prop": "reel",
            "panels": [
                {
                    "narration": "One Monday, the snail film was standing still. Nobody had stopped it. Everybody was quite sure about that.",
                    "dialogue": [("tomas", "它为什么停了？", "Why did it stop?")],
                    "shot": "The workshop; the film maker frowns at a reel that has stopped turning, the runner beside it.",
                    "characters": ["tomas", "pip"],
                    "props": ["reel"],
                    "draw": [
                        WORKSHOP,
                        person("tomas", 270, 530, "worry", "hip", "chin"),
                        table(400, 380, 250),
                        reel(520, 318, 1.15),
                        person("pip", 690, 540, "flat", "down", "down", 1.2),
                    ],
                },
                {
                    "narration": "Mara blamed Friday. Tomas blamed the snail. Pip looked under the table, where reasons sometimes fall.",
                    "dialogue": [("mara", "我不记得了。", "I do not remember.")],
                    "shot": "The office; the director shrugs, the film maker points away, and a snail minds its own business.",
                    "characters": ["mara", "tomas"],
                    "props": ["snail"],
                    "draw": [
                        OFFICE,
                        person("mara", 230, 530, "worry", "wide", "wide"),
                        person("tomas", 610, 530, "flat", "point", "hip"),
                        snail(430, 500, 0.8),
                    ],
                },
            ],
        },
        {
            "title": "A line for every change",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "So Bo the gatekeeper put a big book by the door. Whoever changed a film had to write one line: who, where, and what was different now.",
                    "dialogue": [("bo", "先写，再走。", "Write first, then go.")],
                    "shot": "By the studio door; the gatekeeper stands behind a table with a big open book.",
                    "characters": ["bo", "pip"],
                    "props": ["ledger"],
                    "draw": [
                        DOOR,
                        person("bo", 390, 500, "smile", "point", "hip"),
                        table(230, 400, 330),
                        ledger(395, 372, 1.05),
                        person("pip", 130, 540, "smile", "down", "point", 1.2),
                    ],
                },
                {
                    "narration": "One day Tomas moved a film forward, and only then looked for the pen. It was empty. So Bo moved the film back to where it had been.",
                    "dialogue": [("bo", "没有这一行，就没有改动。", "No line, no change.")],
                    "shot": "By the door; the gatekeeper holds the reel back while the film maker holds an empty pen.",
                    "characters": ["tomas", "bo"],
                    "props": ["reel", "ledger"],
                    "draw": [
                        DOOR,
                        person("tomas", 180, 530, "sad", "up", "down"),
                        path("M112 262 l14 -52", width=10, stroke="#2d5d8a"),
                        table(270, 420, 190, 80),
                        ledger(365, 398, 0.7),
                        person("bo", 540, 530, "flat", "hip", "reach"),
                        reel(688, 345, 0.85),
                    ],
                },
            ],
        },
        {
            "title": "The rubber",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "On Friday Mara made a silly choice. That night she came back with a rubber, and rubbed until her arm hurt. The page did not give up a single letter.",
                    "dialogue": [("mara", "它擦不掉！", "It will not rub out!")],
                    "shot": "Night by the door; the director leans over the big book with a pink rubber in her hand.",
                    "characters": ["mara"],
                    "props": ["ledger"],
                    "draw": [
                        NIGHT_DOOR,
                        person("mara", 230, 530, "worry", "hip", "reach", 1.7),
                        table(290, 410, 330),
                        ledger(470, 378, 1.15),
                        rect(366, 326, 44, 24, "#e78fa0", 4, 6),
                    ],
                },
                {
                    "narration": "Bo showed her the next empty line. A mistake is never taken out of the book. The better choice goes underneath it, and both are true.",
                    "dialogue": [("bo", "写在下面。", "Write it underneath.")],
                    "shot": "The gatekeeper points at the open book; the director listens with a hand on her chin.",
                    "characters": ["bo", "mara"],
                    "props": ["ledger"],
                    "draw": [
                        DOOR,
                        person("mara", 170, 530, "flat", "hip", "chin", 1.5),
                        table(270, 410, 230),
                        ledger(385, 380, 0.95),
                        person("bo", 590, 530, "smile", "point", "hip", 1.5),
                    ],
                },
                {
                    "narration": "Then Mara and Tomas arrived together, both with news, and both wanted the pen. Bo let them write one after the other, so every line had its own number.",
                    "dialogue": [("bo", "一个一个来。", "One at a time.")],
                    "shot": "By the door; the director and the film maker reach from both sides, the gatekeeper stands between them.",
                    "characters": ["mara", "bo", "tomas"],
                    "props": ["ledger"],
                    "draw": [
                        DOOR,
                        person("bo", 400, 500, "flat", "wide", "wide"),
                        table(290, 420, 220, 80),
                        ledger(400, 396, 0.75),
                        person("mara", 130, 540, "open", "down", "point"),
                        person("tomas", 680, 540, "smile", "point", "down"),
                    ],
                },
            ],
        },
        {
            "title": "The page that answers",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "The next Monday, another film was standing still. This time nobody looked under the table. Pip opened the book and read the last line out loud.",
                    "dialogue": [("pip", "太贵了。星期五。玛拉。", "Too expensive. Friday. Mara.")],
                    "shot": "By the door; the runner reads from the big book and the director looks at the ceiling.",
                    "characters": ["pip", "mara"],
                    "props": ["ledger"],
                    "draw": [
                        DOOR,
                        table(230, 410, 280),
                        ledger(370, 380, 1),
                        person("pip", 160, 540, "open", "down", "point", 1.3),
                        person("mara", 620, 530, "worry", "hip", "chin"),
                    ],
                },
                {
                    "narration": "Programmers call the book an audit trail, and keep it in Postgres. A change and its line are one transaction: both are saved, or neither is.",
                    "dialogue": [("mara", "至少名字写对了。", "At least it spelled my name right.")],
                    "shot": "The cinema; everyone watches the snail film run again.",
                    "characters": ["mara", "bo", "tomas"],
                    "props": ["snail"],
                    "draw": [
                        flat(0, 0, 800, 600, "#4b4166"),
                        screen(220, 50, 360, 230),
                        path("M232 232 L568 232", width=6, stroke="#8a8577"),
                        snail(395, 190, 0.95),
                        person("mara", 170, 545, "smile", "hip", "down", 1.3),
                        person("bo", 400, 555, "smile", "down", "hip", 1.2),
                        person("tomas", 630, 545, "smile", "down", "up", 1.3),
                    ],
                },
            ],
        },
    ],
}
