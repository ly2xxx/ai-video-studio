from draw import (
    circle,
    flat,
    hatch,
    key,
    lamp,
    ledger,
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

OFFICE = room("#f6e0b5", "#b98a5a")
CELLAR = room("#a9a3b8", "#6f6680") + lamp(400, 60)
MAP = (
    rect(300, 70, 230, 170, "#fdf8ea", 6, 4)
    + path("M320 210 Q370 120 420 190 T510 95", width=5, stroke="#8a8577")
    + rect(322, 178, 34, 34, "#d8662f", 4)
    + path("M318 180 L339 160 L360 180 Z", "#c23b30", 4)
    + rect(478, 104, 34, 28, "#2f9bb3", 4)
    + path("M474 106 L495 86 L516 106 Z", "#2d5d8a", 4)
)
DOOR = rect(560, 150, 160, 305, "#7a4f35", 6) + circle(580, 320, 8, "#e0a526")


STORY = {
    "film": "004-one-hatch-for-every-writer",
    "title": "One Hatch for Every Writer",
    "logline": "Three writers want to be asked in three ways, until the studio puts a hatch in the wall.",
    "lesson": "Piece 4 of the AgentOS film studio: one gateway to every text model, with its costs written down.",
    "scenes": [
        {
            "title": "Three writers",
            "prop": "typewriter",
            "panels": [
                {
                    "narration": "The studio had three writers. One lived across the street. One lived at the end of the post road. And one was a tin typewriter that had to be wound up.",
                    "dialogue": [("tomas", "我该找谁？", "Which one shall I ask?")],
                    "shot": "The office; the film maker looks at a map with two houses, the tin typewriter stands on a table.",
                    "characters": ["tomas"],
                    "props": ["typewriter"],
                    "draw": [
                        OFFICE,
                        MAP,
                        person("tomas", 190, 535, "flat", "hip", "chin"),
                        table(480, 400, 230),
                        typewriter(585, 358, 0.95),
                    ],
                },
                {
                    "narration": "Each of them wanted to be asked in a different way. One took letters, one took postcards, and one opened the door only after three knocks. Tomas always mixed them up.",
                    "dialogue": [("tomas", "咚，咚，咚？", "Knock, knock, knock?")],
                    "shot": "In front of a closed house door; the film maker knocks with a letter in the other hand.",
                    "characters": ["tomas"],
                    "props": ["scrap"],
                    "draw": [
                        flat(0, 0, 800, 600, "#cfe3df"),
                        flat(0, 455, 800, 145, "#a9b98a"),
                        path("M0 455 L800 455", width=5),
                        window(90, 110),
                        DOOR,
                        person("tomas", 430, 535, "worry", "hold", "reach", 1.55),
                        scrap(366, 350, -8, 0.8),
                        path("M584 268 l16 -14 M592 290 l22 -4 M584 312 l18 8", width=5, stroke="#d8662f"),
                    ],
                },
            ],
        },
        {
            "title": "The hatch",
            "prop": "hatch",
            "panels": [
                {
                    "narration": "So Mara had a hatch put into the wall, with a bell beside it. One form goes in, and one script comes out.",
                    "dialogue": [("mara", "以后都来这里。", "From now on, everybody comes here.")],
                    "shot": "The office; the director shows a new wooden hatch with a yellow bell to the film maker, who holds a form.",
                    "characters": ["mara", "tomas"],
                    "props": ["hatch", "ticket"],
                    "draw": [
                        OFFICE,
                        hatch(400, 255, 1.45),
                        person("mara", 640, 535, "smile", "point", "hip"),
                        person("tomas", 165, 535, "open", "hip", "hold"),
                        ticket(212, 352, (True, True, True), 0.6, 6),
                    ],
                },
                {
                    "narration": "Behind the hatch the writer can change on any afternoon. In front of it nothing changes: the same form, the same bell, the same shelf.",
                    "dialogue": [("tomas", "今天是谁写的？", "Who is writing today?")],
                    "shot": "The hatch from close by with a script on its shelf; the film maker bends to look into the dark.",
                    "characters": ["tomas"],
                    "props": ["hatch", "scrap"],
                    "draw": [
                        flat(0, 0, 800, 600, "#f6e0b5"),
                        flat(0, 520, 800, 80, "#b98a5a"),
                        path("M0 520 L800 520", width=5),
                        hatch(490, 270, 2.2),
                        scrap(475, 335, -4, 1.35),
                        person("tomas", 165, 575, "flat", "down", "chin", 1.9, 6),
                    ],
                },
            ],
        },
        {
            "title": "What it costs",
            "prop": "ledger",
            "panels": [
                {
                    "narration": "With every script came a small bill: so many words read, so many words written. Pip copied each bill into the ledger before anybody read the jokes.",
                    "dialogue": [("pip", "一分钱也不漏。", "Not one penny is left out.")],
                    "shot": "Beside the hatch; the little runner copies a small bill into the big open book on a table.",
                    "characters": ["pip"],
                    "props": ["ledger", "scrap", "hatch"],
                    "draw": [
                        OFFICE,
                        hatch(190, 235, 1.2),
                        table(420, 410, 300),
                        ledger(585, 372, 1),
                        person("pip", 365, 540, "smile", "hold", "reach", 1.5),
                        scrap(322, 352, 5, 0.75),
                    ],
                },
                {
                    "narration": "One script came without an ending. Pip pinned a note to it that said exactly what was missing, and pushed it through the hatch again.",
                    "dialogue": [("pip", "少了结尾。", "The ending is missing.")],
                    "shot": "The little runner holds up a torn script in front of the hatch; the director looks at it with a worried face.",
                    "characters": ["pip", "mara"],
                    "props": ["scrap", "hatch"],
                    "draw": [
                        OFFICE,
                        hatch(560, 250, 1.4),
                        person("pip", 390, 535, "flat", "down", "reach", 1.5),
                        scrap(524, 352, 6, 1.05),
                        path("M546 336 l16 -14", width=6, stroke="#c23b30"),
                        person("mara", 170, 535, "worry", "hip", "chin"),
                    ],
                },
                {
                    "narration": "The second script was good. But both had been paid for, so both stand in the ledger. Had the second been wrong as well, Pip would have stopped asking.",
                    "dialogue": [("mara", "两次就够了。", "Twice is enough.")],
                    "shot": "The director points at the open book on the table; the little runner holds the new script.",
                    "characters": ["mara", "pip"],
                    "props": ["ledger", "scrap"],
                    "draw": [
                        OFFICE,
                        window(70, 90),
                        table(270, 415, 260),
                        ledger(400, 377, 1),
                        person("mara", 170, 535, "smile", "hip", "point"),
                        person("pip", 630, 535, "smile", "hold", "down", 1.45),
                        scrap(596, 356, -5, 0.85),
                    ],
                },
            ],
        },
        {
            "title": "Behind the hatch",
            "prop": "key",
            "panels": [
                {
                    "narration": "Most writers want to see a key before they start. It hangs behind the hatch. No script, no bill and no complaint ever says what it looks like.",
                    "dialogue": [("bo", "钥匙不出这个门。", "The key stays in here.")],
                    "shot": "The dark side of the hatch; the gatekeeper stands in front of a small yellow key on a hook.",
                    "characters": ["bo"],
                    "props": ["key", "hatch"],
                    "draw": [
                        room("#8d86a3", "#5d5570"),
                        hatch(210, 250, 1.35, from_behind=True),
                        rect(520, 120, 110, 24, "#7a4f35", 5, 4),
                        path("M575 144 L575 162", width=5),
                        key(575, 182, 1.5),
                        person("bo", 420, 540, "flat", "hip", "reach", 1.55),
                    ],
                },
                {
                    "narration": "On practice days the tin typewriter sits behind the hatch. It needs no key and sends no bill, and it always writes the same story.",
                    "dialogue": [("tomas", "又是蜗牛。", "The snail again.")],
                    "shot": "The cellar; the tin typewriter writes on a table under a lamp and the film maker reads its page.",
                    "characters": ["tomas"],
                    "props": ["typewriter", "snail"],
                    "draw": [
                        CELLAR,
                        table(330, 400, 340),
                        typewriter(445, 350, 1.15),
                        snail(608, 368, 0.75),
                        person("tomas", 180, 540, "flat", "hip", "hold", 1.55),
                        scrap(228, 348, 5, 0.9),
                    ],
                },
                {
                    "narration": "Programmers call the hatch a gateway. The studio asks in one way only. Who answers is one line in a file, and it can be another line tomorrow.",
                    "dialogue": [("pip", "请按铃。", "Please ring the bell.")],
                    "shot": "The cinema; the snail is on the screen, below it the little runner, the film maker and the director watch.",
                    "characters": ["pip", "tomas", "mara"],
                    "props": ["snail", "hatch"],
                    "draw": [
                        flat(0, 0, 800, 600, "#4b4166"),
                        screen(90, 40, 330, 190),
                        path("M102 186 L408 186", width=6, stroke="#8a8577"),
                        snail(250, 144, 0.95),
                        hatch(610, 165, 1.15),
                        person("tomas", 150, 550, "smile", "hip", "down", 1.35),
                        person("mara", 330, 550, "smile", "down", "hip", 1.35),
                        person("pip", 600, 550, "smile", "down", "up", 1.35),
                    ],
                },
            ],
        },
    ],
}
