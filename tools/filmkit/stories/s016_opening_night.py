from draw import (
    cabinet,
    camera,
    checklist,
    coat,
    form,
    hall,
    hatch,
    key,
    ledger,
    person,
    picture,
    reel,
    room,
    snail,
    suitcase,
    table,
)

HALL = room("#f0d9b0", "#a97a4e")
WORKSHOP = room("#cfdcc4", "#8d7a5c")
OFFICE = room("#e6c9bd", "#94664a")
YARD = room("#bfe0e6", "#9bb27a")
EVENING = room("#5b6a96", "#4d6152")

STORY = {
    "film": "016-opening-night",
    "title": "Opening Night",
    "logline": "The hall stands, the suitcase is there, and one printed form decides how many counters open, who waits for whom, and how everybody changes coats without a visitor noticing.",
    "lesson": "Piece 16 of the AgentOS film studio: one chart with a few values to fill in, secrets by name only, tables made once before anybody starts, closed doors between the parts, updates and a way back, and a runbook that ends with a real film.",
    "scenes": [
        {
            "title": "Fill in the blanks",
            "prop": "form",
            "panels": [
                {
                    "narration": "The hall is ready, and Pip has the suitcase. But a hall isn't a kitchen table. How many counters? How big a night shift? Which storeroom? Everybody shouts a different number, and Tomas shouts two.",
                    "dialogue": [("pip", "听谁的？", "Who do I listen to?")],
                    "shot": "The little runner stands with a worried face beside the open suitcase, which has a reel in it; the hall is behind.",
                    "characters": ["pip"],
                    "props": ["suitcase", "hall"],
                    "draw": [
                        YARD,
                        hall(590, 455, 1.0),
                        suitcase(430, 565, 1.0, [reel(-60, -120, 0.7), reel(20, -124, 0.7)]),
                        person("pip", 160, 565, "worry", "wide", "chin", 1.6),
                    ],
                },
                {
                    "narration": "Quill has one printed form for all halls. What never changes is printed on it. What differs is a yellow blank: two counters here, one there. Whoever writes nonsense into a blank gets the form back.",
                    "dialogue": [("quill", "填空就行。", "Just fill in the blanks.")],
                    "shot": "The librarian points to a big form with grey lines and three yellow blanks.",
                    "characters": ["quill"],
                    "props": ["form"],
                    "draw": [OFFICE, form(510, 260, 1.9, 3), person("quill", 180, 565, "smile", "hip", "point", 1.6)],
                },
                {
                    "narration": "There's no password on the form, because it hangs on the wall and everybody reads it. It only says in which drawer the password lies. Bo has the drawer. Bo is sitting in front of it.",
                    "dialogue": [("bo", "问我。", "Ask me.")],
                    "shot": "The gatekeeper stands before a cabinet with drawers; a yellow key hangs above it.",
                    "characters": ["bo"],
                    "props": ["cabinet", "key"],
                    "draw": [
                        HALL,
                        cabinet(560, 560, 1.35),
                        key(350, 130, 1.3, -10),
                        person("bo", 210, 565, "flat", "hip", "hip", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "Somebody is always there",
            "prop": "hatch",
            "panels": [
                {
                    "narration": "In the hall there's a caretaker who reads the form all day long. It says: two counters. One has just fallen over. So the caretaker puts up a new one, and doesn't even ask who did it.",
                    "dialogue": [("tomas", "不是我！", "It wasn't me!")],
                    "shot": "Two hatches with bells in the wall; the film maker holds up both hands.",
                    "characters": ["tomas"],
                    "props": ["hatch"],
                    "draw": [
                        HALL,
                        hatch(390, 230, 1.05),
                        hatch(640, 230, 1.05),
                        person("tomas", 170, 565, "worry", "up", "up", 1.6),
                    ],
                },
                {
                    "narration": "Before anybody starts, the big book gets its lines, from one hand only. The others wait until they see the new lines. Once, three drew lines at the same time. It looked like a fishing net.",
                    "dialogue": [("quill", "一个人画线。", "One of us draws the lines.")],
                    "shot": "The librarian leans over the open ledger on a table.",
                    "characters": ["quill"],
                    "props": ["ledger"],
                    "draw": [
                        WORKSHOP,
                        table(320, 430, 360, 100),
                        ledger(500, 376, 1.35),
                        person("quill", 170, 565, "flat", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "The parts of the studio talk to each other, and to nobody else. The counter may ask the book, the night shift may, too. A stranger from the next room knocks and hears nothing, not even a no.",
                    "dialogue": [("bo", "没人。", "Nobody's here.")],
                    "shot": "The gatekeeper stands beside a closed shutter in the wall and holds up a hand.",
                    "characters": ["bo"],
                    "props": ["hatch"],
                    "draw": [OFFICE, hatch(530, 240, 1.7, True), person("bo", 210, 565, "flat", "hip", "up", 1.6)],
                },
            ],
        },
        {
            "title": "New coats",
            "prop": "coat",
            "panels": [
                {
                    "narration": "On Thursday there are new coats, with a better pocket. Everybody changes, but not all at once. First a new coat stands at the counter. Only then may the old one go home. No visitor notices.",
                    "dialogue": [("mara", "换好了？", "Changed already?")],
                    "shot": "Two work coats hang on the wall, a grey one and a blue one; the director looks on, surprised.",
                    "characters": ["mara"],
                    "props": ["coat"],
                    "draw": [
                        HALL,
                        coat(420, 150, 1.4, "#8397a6"),
                        coat(655, 150, 1.4),
                        person("mara", 180, 565, "open", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "The night shift does it the other way around, for there's only room for one camera. The old one finishes its scene and leaves. The next one carries on with scene four.",
                    "dialogue": [("tomas", "先拍完。", "Finish the scene first.")],
                    "shot": "The film maker stands behind a camera that looks at the snail on a table; the evening is dark.",
                    "characters": ["tomas"],
                    "props": ["camera", "snail", "reel"],
                    "draw": [
                        EVENING,
                        camera(370, 555, 1.5),
                        table(520, 440, 230, 90),
                        snail(585, 402, 0.8),
                        reel(708, 408, 0.7),
                        person("tomas", 160, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "The new coat doesn't fit? Quill has kept the last form. One word, and everything is as it was yesterday. Only the book keeps its new lines, drawn so that the old coats can read them, too.",
                    "dialogue": [("quill", "昨天的还在。", "I kept yesterday's.")],
                    "shot": "The librarian holds two forms side by side above the open ledger.",
                    "characters": ["quill"],
                    "props": ["form", "ledger"],
                    "draw": [
                        OFFICE,
                        form(400, 210, 1.15, -5),
                        form(610, 210, 1.15, 5),
                        table(340, 440, 330, 90),
                        ledger(505, 396, 0.95),
                        person("quill", 160, 565, "smile", "hip", "point", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "The light goes out",
            "prop": "picture",
            "panels": [
                {
                    "narration": "The way there is written in a booklet: build the hall, send the boxes, fill in the form, order one film. Mara has never built a thing. After the last line there's a snail on the wall.",
                    "dialogue": [("mara", "连我都行！", "Even I can do it!")],
                    "shot": "The director cheers beside a clipboard with green signs; the snail shines on a cloth on the wall.",
                    "characters": ["mara"],
                    "props": ["checklist", "picture", "snail"],
                    "draw": [
                        WORKSHOP,
                        picture(560, 210, [snail(0, 48, 1.2)], 1.0),
                        checklist(330, 400, (True, True, True, True), 1.0, -5),
                        person("mara", 160, 565, "open", "up", "reach", 1.6),
                    ],
                },
                {
                    "narration": "Then the whole town sits there. Every sentence of this film knows where it comes from. The four rules were kept, somebody said yes, and every scene was paid for once. Bo has checked it. Twice.",
                    "dialogue": [("bo", "可以开始。", "You may begin.")],
                    "shot": "In the dark hall the gatekeeper stands beside the big bright cloth with the snail.",
                    "characters": ["bo"],
                    "props": ["picture", "snail"],
                    "draw": [
                        EVENING,
                        picture(520, 240, [snail(-20, 48, 1.4)], 1.3),
                        person("bo", 170, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "Programmers say: Kubernetes and Helm. Pip says: a hall and a form. The snail crosses the finish line, very slowly, and everybody claps. Outside stands the red suitcase, shut and ready. There are other towns, too.",
                    "dialogue": [("pip", "再来一部？", "One more film?")],
                    "shot": "The little runner waves beside the shut red suitcase; the hall behind has a red roof.",
                    "characters": ["pip"],
                    "props": ["suitcase", "hall"],
                    "draw": [
                        EVENING,
                        hall(560, 470, 1.35),
                        suitcase(350, 568, 0.85, open_=False),
                        person("pip", 150, 565, "open", "up", "reach", 1.6),
                    ],
                },
            ],
        },
    ],
}
