from draw import (
    board,
    camera,
    desk,
    hatch,
    lamps,
    ledger,
    page,
    path,
    person,
    rect,
    reel,
    room,
    shelf,
    slip,
    snail,
    strip,
    table,
    ticket,
    typewriter,
    window,
)

HALL = room("#f0d9b0", "#a97a4e")
WORKSHOP = room("#cfdcc4", "#8d7a5c")
OFFICE = room("#e6c9bd", "#94664a")
DIM = room("#4b4766", "#3a3548")
YELLOW, BLUE, GREEN = "#e0a526", "#8fc1d6", "#a8cfae"
STAIRS = path(
    "M330 455 L330 415 L390 415 L390 375 L450 375 L450 335 L510 335 L510 295 L800 295 L800 455 Z", "#b98a5a", 5
)
EMPTY_BOX = rect(-94, -152, 24, 24, "#ffffff", 4, 3)

STORY = {
    "film": "013-a-desk-for-mara",
    "title": "A Desk for Mara",
    "logline": "To see one film being made, Mara has to climb all the stairs of the studio, until Tomas builds a desk that shows everything and decides nothing.",
    "lesson": "Piece 13 of the AgentOS film studio: a web app with three views on one API, a script's changes shown line by line, a yes that belongs to the version on the screen, words that are never lost, and signs that need no colour.",
    "scenes": [
        {
            "title": "Too many stairs",
            "prop": "ticket",
            "panels": [
                {
                    "narration": "The studio is clever by now, but it's hard on the feet. The ticket is at the door, the script is upstairs, the reels are across the yard. To know one thing, Mara climbs all the stairs.",
                    "dialogue": [("mara", "我的脚！", "My poor feet!")],
                    "shot": "A flight of stairs with a hatch at the top; the director stands before it, tired, a ticket on the wall.",
                    "characters": ["mara"],
                    "props": ["ticket", "hatch"],
                    "draw": [
                        HALL,
                        STAIRS,
                        hatch(650, 200, 0.95),
                        ticket(330, 170, (True, None, None), 0.95, -4),
                        person("mara", 180, 565, "worry", "hip", "chin", 1.6),
                    ],
                },
                {
                    "narration": "So Tomas builds a desk. It has room for three things only. Here you ask for a film. Here you read the script. Here you watch the film being made.",
                    "dialogue": [("tomas", "三件事，一张桌。", "Three things, one desk.")],
                    "shot": "The film maker presents a desk with a framed sheet that shows a ticket, a page and a small lamp row.",
                    "characters": ["tomas"],
                    "props": ["desk", "ticket", "page", "lamps"],
                    "draw": [
                        WORKSHOP,
                        desk(
                            510,
                            555,
                            [
                                ticket(-76, -182, (True, None, None), 0.6),
                                page(-4, -182, 0.56),
                                lamps(74, -182, (True, None), 0.48),
                            ],
                            1.45,
                        ),
                        person("tomas", 150, 565, "open", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "At the first place there's a small box. Tick it, and the studio won't wait for your yes. Under the box it says what that means: a film that costs too much is stopped, not asked about.",
                    "dialogue": [("mara", "小字我也看。", "I read small print, too.")],
                    "shot": "The director leans to the desk, whose sheet shows one large empty box beside a slip; the board hangs behind.",
                    "characters": ["mara"],
                    "props": ["desk", "slip", "board"],
                    "draw": [
                        OFFICE,
                        board(92, 135, (True, True, True, True), 0.95),
                        desk(
                            360,
                            555,
                            [
                                EMPTY_BOX,
                                path("M-56 -140 L88 -140", width=6, stroke="#8a8577"),
                                slip(0, -206, 0, 0.95),
                            ],
                            1.35,
                        ),
                        person("mara", 660, 565, "flat", "reach", "chin", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "One line in red",
            "prop": "page",
            "panels": [
                {
                    "narration": "The writer sends a second script. It looks just like the first. The desk shows them as one page: the old line crossed out in red, the new one in green. Nobody hunts for one word in ten pages.",
                    "dialogue": [("mara", "就这一句？", "Only this line?")],
                    "shot": "A large page with one red line crossed out and one green line below; the director points at it.",
                    "characters": ["mara"],
                    "props": ["page", "typewriter"],
                    "draw": [
                        OFFICE,
                        page(330, 235, 2.15, -2),
                        table(500, 440, 240, 90),
                        typewriter(630, 400, 0.85),
                        person("mara", 130, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
                {
                    "narration": "Mara is in the middle of a long wish when another script comes in. The first desk swept the wish off the table. This one leaves it where it is, and says quietly that there is something new.",
                    "dialogue": [("mara", "我还没写完！", "I'm not done writing!")],
                    "shot": "The director writes at a table with a slip; behind on the desk a new page has appeared.",
                    "characters": ["mara"],
                    "props": ["slip", "desk", "page"],
                    "draw": [
                        OFFICE,
                        window(60, 80),
                        desk(560, 500, [page(-55, -183, 0.72, changed=False), page(50, -183, 0.72)], 1.3),
                        person("mara", 200, 565, "open", "up", "reach", 1.6),
                        table(230, 470, 170, 100),
                        slip(320, 446, -4, 0.95),
                    ],
                },
                {
                    "narration": "Upstairs Mara reads the first script and says yes. Downstairs the second one has just arrived. Which one was the yes for? The desk stops: you haven't seen this page yet. A yes belongs to what you've read.",
                    "dialogue": [("bo", "先读，再点头。", "Read first. Then nod.")],
                    "shot": "The gatekeeper holds up a hand between the director and a page with a green line.",
                    "characters": ["mara", "bo"],
                    "props": ["page"],
                    "draw": [
                        HALL,
                        page(640, 220, 1.6, 3),
                        person("mara", 140, 565, "worry", "hip", "up", 1.6),
                        person("bo", 420, 565, "flat", "up", "point", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "Four lamps",
            "prop": "lamps",
            "panels": [
                {
                    "narration": "At the third place there's a lamp for each scene. Two are done, one is being filmed, one needs somebody. And since not everybody sees red and green, each lamp has a sign: a tick, three dots, a cross.",
                    "dialogue": [("quill", "不看颜色也行。", "It works without colors.")],
                    "shot": "A row of four lamps with ticks, dots and a cross; the librarian stands below and looks up.",
                    "characters": ["quill"],
                    "props": ["lamps", "strip"],
                    "draw": [
                        WORKSHOP,
                        lamps(460, 170, (True, True, None, False), 1.75),
                        table(330, 440, 400, 100),
                        strip(530, 388, (YELLOW, BLUE), 0.85, -2),
                        person("quill", 150, 565, "smile", "hip", "point", 1.6),
                    ],
                },
                {
                    "narration": "Next to the cross stands the reason, in plain words, and what can be done about it: write the scene another way, or take another camera. The other three stay as they are, and the desk says so.",
                    "dialogue": [("tomas", "换个说法试试。", "Let's put it differently.")],
                    "shot": "The film maker at the desk, whose sheet shows a red lamp beside a page; a camera waits on the side.",
                    "characters": ["tomas"],
                    "props": ["desk", "lamps", "page", "camera"],
                    "draw": [
                        WORKSHOP,
                        desk(400, 555, [lamps(-66, -184, (False,), 1), page(44, -183, 0.76)], 1.4),
                        person("tomas", 130, 565, "flat", "chin", "reach", 1.6),
                        camera(690, 560, 1.15),
                    ],
                },
                {
                    "narration": "Then Quill turns the lights off and works the desk by touch. Every button says its name, one after the other, in the right order. A desk that only works for good eyes is half a desk.",
                    "dialogue": [("quill", "闭着眼也会。", "I can do it blindfolded.")],
                    "shot": "In a dark room the librarian reaches for the desk, calm and smiling; the moon stands in the window.",
                    "characters": ["quill"],
                    "props": ["desk", "lamps"],
                    "draw": [
                        DIM,
                        window(100, 60, 130, 130, night=True),
                        desk(420, 555, [lamps(0, -178, (True, True, True), 0.8)], 1.35),
                        person("quill", 160, 565, "smile", "hip", "reach", 1.6),
                    ],
                },
            ],
        },
        {
            "title": "The desk goes dark",
            "prop": "desk",
            "panels": [
                {
                    "narration": "One afternoon Pip trips over the cable. The desk goes dark. Everybody holds their breath. But the camera downstairs just goes on, because the desk never made the film. It only showed it.",
                    "dialogue": [("pip", "我什么都没碰！", "I didn't touch anything!")],
                    "shot": "The sheet of the desk is dark; the little runner lifts both arms beside it, a cable at the feet.",
                    "characters": ["pip"],
                    "props": ["desk"],
                    "draw": [
                        OFFICE,
                        desk(330, 555, (), 1.45, on=False),
                        path("M470 540 Q530 590 585 566", width=6),
                        person("pip", 638, 565, "worry", "wide", "wide", 1.6),
                    ],
                },
                {
                    "narration": "Mara walks to another desk in another room. The same film, the same four lamps, the same page. What is true stands in the big book. A desk just reads it out.",
                    "dialogue": [("mara", "哪张桌子都一样。", "Any desk will do.")],
                    "shot": "A second desk shows a row of lamps; the big ledger lies open on a table, the director is relieved.",
                    "characters": ["mara"],
                    "props": ["desk", "ledger", "lamps"],
                    "draw": [
                        HALL,
                        table(30, 440, 230, 100),
                        ledger(145, 392, 1.0),
                        desk(420, 555, [lamps(0, -178, (True, True, None, True), 0.68)], 1.35),
                        person("mara", 690, 565, "smile", "reach", "hip", 1.6),
                    ],
                },
                {
                    "narration": "In the evening the film runs on the desk. Programmers call the desk a front end. A good one shows what is true, says what can be done next, and never loses a word you wrote.",
                    "dialogue": [("mara", "今天没爬楼梯。", "No stairs today.")],
                    "shot": "The yellow snail is on the sheet of the desk; the director and the film maker watch it happily.",
                    "characters": ["mara", "tomas"],
                    "props": ["desk", "snail", "reel"],
                    "draw": [
                        OFFICE,
                        shelf(20, 60, 190, 1),
                        reel(690, 130, 0.9),
                        desk(400, 555, [snail(-6, -168, 0.92)], 1.4),
                        person("mara", 120, 565, "open", "hip", "up", 1.6),
                        person("tomas", 680, 565, "smile", "chin", "hip", 1.6),
                    ],
                },
            ],
        },
    ],
}
