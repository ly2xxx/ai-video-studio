from draw import (
    blueprint,
    broom,
    checklist,
    hall,
    key,
    lamp,
    ledger,
    person,
    plug,
    rect,
    reel,
    room,
    scrap,
    shelf,
    suitcase,
    table,
    visitor_pass,
)

HALL = room("#f0d9b0", "#a97a4e")
WORKSHOP = room("#cfdcc4", "#8d7a5c")
OFFICE = room("#e6c9bd", "#94664a")
YARD = room("#bfe0e6", "#9bb27a")
EVENING = room("#5b6a96", "#4d6152")
DOOR = rect(560, 150, 170, 310, "#8a5a34", 6, 4) + rect(690, 300, 14, 14, "#e0a526", 3, 7)

STORY = {
    "film": "015-the-hall-on-paper",
    "title": "The Hall on Paper",
    "logline": "The suitcase needs a very big hall, and instead of a builder with a good memory the studio gets one sheet of blue paper, from which the hall can be built, and taken away again.",
    "lesson": "Piece 15 of the AgentOS film studio: a cloud written down as files, a list of changes before any change, one book of what was built, badges in place of keys, a rehearsal that costs nothing, and a clean end.",
    "scenes": [
        {
            "title": "Nobody carries a hall",
            "prop": "blueprint",
            "panels": [
                {
                    "narration": "The suitcase stands in a very big field. Here the studio is to make films for thousands. But there's no hall, no floor and no socket. Pip holds up the plug and turns around twice.",
                    "dialogue": [("pip", "插哪儿？", "Plug it in where?")],
                    "shot": "In an empty field the little runner stands between the shut red suitcase and a big green plug.",
                    "characters": ["pip"],
                    "props": ["plug", "suitcase"],
                    "draw": [
                        YARD,
                        suitcase(560, 565, 1.15, open_=False),
                        plug(300, 190, 1.5),
                        person("pip", 190, 565, "worry", "wide", "up", 1.6),
                    ],
                },
                {
                    "narration": "Tomas has built halls before, all from memory. Some walls here, a door there. The last one had its door on the roof. Nobody ever found out why, and nobody could build it a second time.",
                    "dialogue": [("tomas", "我都记着呢。", "It's all in my head.")],
                    "shot": "The film maker shows a big hall whose wooden door sits askew on the red roof.",
                    "characters": ["tomas"],
                    "props": ["hall"],
                    "draw": [
                        YARD,
                        hall(520, 520, 1.6, odd=True),
                        person("tomas", 160, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "So Quill unrolls blue paper. On it stands what there should be, not what to do: one piece of land, one floor, three shelves, one storeroom. Whoever builds from it builds the same hall. Always.",
                    "dialogue": [("quill", "写要什么。", "Write what you want.")],
                    "shot": "The librarian points to a large blue sheet with the white lines of a hall, hanging on the wall.",
                    "characters": ["quill"],
                    "props": ["blueprint"],
                    "draw": [
                        OFFICE,
                        shelf(40, 60, 170, 1),
                        blueprint(510, 250, 1.75),
                        person("quill", 170, 565, "smile", "hip", "point", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "What would change?",
            "prop": "checklist",
            "panels": [
                {
                    "narration": "Before anybody lifts a stone, the paper is held against the field. What's missing? What's too much? That makes a list: many things to add, nothing to change, nothing to tear down.",
                    "dialogue": [("mara", "先看清单。", "First the list, please.")],
                    "shot": "The director reaches for a clipboard with green plus signs; the blue paper lies on the table.",
                    "characters": ["mara"],
                    "props": ["checklist", "blueprint"],
                    "draw": [
                        YARD,
                        table(300, 440, 260, 90),
                        blueprint(430, 385, 0.95),
                        checklist(630, 230, (True, True, True, True), 1.5, 5),
                        person("mara", 160, 565, "smile", "hip", "point", 1.6),
                    ],
                },
                {
                    "narration": "Mara reads the list in peace. In the last line it says: tear down the storeroom, with all films in it. One word was changed on the paper, nothing more. The list came before the hammer. Luckily.",
                    "dialogue": [("mara", "等等！", "Wait a moment!")],
                    "shot": "The director throws up a hand before a clipboard whose last line has a red minus; two reels lie on the table.",
                    "characters": ["mara"],
                    "props": ["checklist", "reel"],
                    "draw": [
                        OFFICE,
                        table(330, 440, 180, 90),
                        reel(385, 400, 0.85),
                        reel(455, 400, 0.85),
                        checklist(620, 250, (None, None, False), 1.8, -4),
                        person("mara", 170, 565, "open", "up", "reach", 1.6),
                    ],
                },
                {
                    "narration": "What has been built is written in one book. Two builders with two books would soon have two halls. So there's only one, in a safe place, and whoever writes in it locks the door first.",
                    "dialogue": [("quill", "一本就够。", "One is enough.")],
                    "shot": "The librarian guards the open ledger on a table under a lamp, a yellow key hangs above.",
                    "characters": ["quill"],
                    "props": ["ledger", "key"],
                    "draw": [
                        WORKSHOP,
                        lamp(480, 60),
                        table(330, 430, 300, 100),
                        ledger(480, 380, 1.15),
                        key(660, 200, 1.4, -10),
                        person("quill", 170, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "As small as possible",
            "prop": "hall",
            "panels": [
                {
                    "narration": "Halls cost money by the hour, even when nobody is in them. So Mara crosses out what isn't needed: the second tower, the golden gate, and a gatehouse that alone would cost more than the floor.",
                    "dialogue": [("mara", "小一点。", "Smaller, please.")],
                    "shot": "The director holds up a hand before a small hall that stands on a table.",
                    "characters": ["mara"],
                    "props": ["hall"],
                    "draw": [
                        OFFICE,
                        table(360, 430, 320, 100),
                        hall(520, 430, 0.9),
                        person("mara", 170, 565, "flat", "hip", "up", 1.6),
                    ],
                },
                {
                    "narration": "The night shift needs the storeroom. Tomas would hand out keys. Keys get lost, Bo says, and gives out a badge. It opens this one storeroom, it's good for a few hours, and then there's a new one.",
                    "dialogue": [("bo", "看牌子。", "Show the badge.")],
                    "shot": "The gatekeeper stands before a wooden door and shows a paper pass with a blue edge.",
                    "characters": ["bo"],
                    "props": ["pass"],
                    "draw": [
                        HALL,
                        DOOR,
                        visitor_pass(420, 260, 1.5, -6),
                        person("bo", 190, 565, "flat", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "And who may give orders in the hall? The paper has a line for that, and nobody has filled it in. So nothing is built. An empty line doesn't mean everybody. It means: please think first.",
                    "dialogue": [("bo", "谁？写下来。", "Who? Write it down.")],
                    "shot": "The gatekeeper points to the blue paper; an empty scrap of paper is pinned beside it.",
                    "characters": ["bo"],
                    "props": ["blueprint", "scrap"],
                    "draw": [
                        WORKSHOP,
                        blueprint(500, 220, 1.45),
                        scrap(590, 390, 6, 1.3),
                        person("bo", 180, 565, "flat", "hip", "point", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "Gone again by evening",
            "prop": "broom",
            "panels": [
                {
                    "narration": "First everything is built of cardboard, by builders who only nod. It costs nothing and takes a few seconds. Is the door in the right place? Is the badge right? Then the cardboard goes back into the drawer.",
                    "dialogue": [("quill", "先用纸板。", "Cardboard first.")],
                    "shot": "A small hall of brown cardboard stands on the table; the librarian checks a clipboard beside it.",
                    "characters": ["quill"],
                    "props": ["hall", "checklist"],
                    "draw": [
                        OFFICE,
                        table(290, 430, 300, 100),
                        hall(440, 430, 0.95, fill="#c9a26b"),
                        checklist(680, 230, (True, True, True), 1.2, 5),
                        person("quill", 150, 565, "smile", "hip", "point", 1.6),
                    ],
                },
                {
                    "narration": "In the evening all of it goes, and nothing that costs money may stay behind. But the broom stops at the storeroom. There are still films inside. Somebody has to say it out loud: throw them away.",
                    "dialogue": [("bo", "里面有片子。", "There are films inside.")],
                    "shot": "The gatekeeper holds up a hand before a table with three reels; a broom leans beside it.",
                    "characters": ["bo"],
                    "props": ["broom", "reel"],
                    "draw": [
                        EVENING,
                        table(430, 430, 300, 100),
                        reel(500, 392, 0.9),
                        reel(580, 392, 0.9),
                        reel(660, 392, 0.9),
                        broom(350, 560, 1.25, -8),
                        person("bo", 180, 565, "flat", "hip", "up", 1.6),
                    ],
                },
                {
                    "narration": "Programmers say: infrastructure as code. The hall is on paper, the paper is on the shelf, and tomorrow the same hall stands there again. It's still empty. Pip is already at the door with the suitcase.",
                    "dialogue": [("pip", "轮到我了！", "My turn now!")],
                    "shot": "The little runner waves beside the red suitcase before a big hall with a red roof.",
                    "characters": ["pip"],
                    "props": ["hall", "suitcase"],
                    "draw": [
                        YARD,
                        hall(540, 480, 1.6),
                        suitcase(330, 570, 0.7, open_=False),
                        person("pip", 150, 565, "open", "up", "reach", 1.6),
                    ],
                },
            ],
        },
    ],
}
