"""Write one film's storyboard, script and drawings from its story module; README.md says how to run it."""

import importlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import draw
from PIL import Image
from vdlc.canvas import SceneRecord, build_canvas
from vdlc.lint import planning_notes
from vdlc.script import _render_markdown, validate_panels
from vdlc.vault import load_film

HERE = Path(__file__).parent
CAST = {
    "pip": (
        "Pip",
        "a small friendly robot, grey-blue head with one yellow-tipped antenna, teal body with a little panel of lights",
        "The studio's runner: carries every wish from the director to the workshop, and remembers everything.",
    ),
    "mara": (
        "Mara",
        "a lively film director, dark bob, mustard shirt, blue-grey trousers",
        "Has the ideas, and the last word on every script.",
    ),
    "tomas": (
        "Tomas",
        "a calm film maker with a brown moustache, orange cap and green work shirt",
        "Builds the films downstairs, one scene at a time.",
    ),
    "bo": (
        "Bo",
        "an older gatekeeper with a grey bun, round glasses and a purple cardigan",
        "Keeps the rule book, and applies it the same way to everybody.",
    ),
    "quill": (
        "Quill",
        "an elderly librarian with wild white hair, round glasses and a rust-red waistcoat",
        "Knows where every fact in the studio's library is written.",
    ),
}
PROPS = {
    "ticket": ("The ticket", "a cream paper ticket with an orange top and three boxes to tick"),
    "ledger": ("The ledger", "a big open book with ruled lines"),
    "board": ("The board", "a pale board with four rules, each with a small picture"),
    "scrap": ("The scrap", "a torn scrap of paper with a scribble"),
    "reel": ("The reel", "a grey film reel with five round holes"),
    "hatch": ("The hatch", "a wooden hatch in the wall with a small shelf and a yellow bell"),
    "key": ("The key", "a small yellow key"),
    "typewriter": ("The typewriter", "a grey-blue tin typewriter with a yellow winding key in its side"),
    "slip": ("The slip", "a small cream library slip with three lines and a coloured stripe on top"),
    "cabinet": ("The cabinet", "a brown wooden library cabinet with six drawers and yellow knobs"),
    "tray": ("The tray", "a grey tin tray in which tickets wait"),
    "fish": ("The fish", "a small blue fish with a round eye"),
    "sack": ("The sack", "a sand-coloured sack so long that nobody has seen its end"),
    "crate": ("The crate", "an open wooden crate with a coloured label and white dots that count the films"),
    "pass": ("The pass", "a paper pass with a blue edge and a small clock"),
    "basket": ("The basket", "a red basket by the door, full of film cuttings"),
    "broom": ("The broom", "a yellow broom that sweeps whatever it finds"),
    "camera": ("The camera", "a big dark film camera with two reels on top, on three legs"),
    "token": ("The number", "a round yellow token with a number on it"),
    "clock": ("The clock", "a small alarm clock with two yellow bells; its red slice is the time still to wait"),
    "bell": ("The bell", "a big yellow bell under the ceiling that rings when the shift is over"),
    "strip": ("The strip", "a strip of film with one small picture for each scene"),
    "thread": ("The thread", "a long yellow thread that goes from pin to pin, with a paper tag at each"),
    "desk": ("The desk", "a wooden desk with a big pale sheet in an orange frame that shows what the studio is doing"),
    "page": ("The page", "a page of a script with an old line crossed out in red and a new line in green"),
    "lamps": ("The lamps", "a row of small lamps, one for each scene, with a tick, three dots or a cross"),
    "suitcase": ("The suitcase", "a red suitcase with brass locks that holds a whole studio"),
    "plug": ("The plug", "a big green plug with two pins and a black cable"),
    "blueprint": ("The blue paper", "a big sheet of blue paper with the plan of a hall in white lines"),
    "hall": ("The hall", "a big hall with a round red roof, two windows and a wooden door"),
    "checklist": ("The list", "a clipboard with short lines, green plus signs and red minus signs"),
    "form": ("The form", "a printed form with grey lines and yellow blanks to fill in"),
    "coat": ("The coat", "a blue work coat with a yellow pocket on a hook"),
    "picture": ("The picture on the wall", "a big white cloth on the wall that shows a film"),
    "snail": ("The snail", "a yellow snail with an orange shell, the star of the studio's films"),
}
STYLE = "2p5d-ink"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cards(root: Path) -> None:
    for name, (shown, look, who) in CAST.items():
        write(
            root / f"cards/characters/{name}.md",
            f"---\ntype: character\nid: {name}\nname: {shown}\nstatus: ready\nface_refs: []\n---\n\n# {shown}\n\n## Who\n\n{who}\n\n"
            f"## Prompt text (compiled into every shot)\n\n> {look}\n",
        )
        write(
            root / f"cards/kit/{name}.svg",
            draw.svg(
                draw.flat(0, 0, 400, 500, "#f3ead2"),
                draw.ellipse(200, 462, 130, 16, "#d9cba6", 0),
                draw.person(
                    name,
                    200,
                    462,
                    "smile",
                    "hip" if name in ("mara", "tomas") else "down",
                    "up" if name == "pip" else "down",
                    1.75,
                ),
                width=400,
                height=500,
            ),
        )
    pictures = {
        "ticket": draw.ticket(200, 250, (True, None, None), 2.4),
        "ledger": draw.ledger(200, 250, 2),
        "board": draw.board(200, 250, scale=1.8),
        "scrap": draw.scrap(200, 250, 0, 3.2),
        "reel": draw.reel(200, 250, 2.6),
        "snail": draw.snail(190, 270, 1.8),
        "hatch": draw.hatch(180, 250, 1.7),
        "key": draw.key(200, 180, 2.8),
        "typewriter": draw.typewriter(190, 270, 1.9),
        "slip": draw.slip(200, 250, 0, 3),
        "cabinet": draw.cabinet(200, 400, 1.3),
        "tray": draw.tray(200, 280, 3, 2.4),
        "fish": draw.fish(200, 250, 2.4),
        "sack": draw.sack(whole=True),
        "crate": draw.crate(200, 320, 2, 2, [draw.reel(0, -66, 0.9)]),
        "pass": draw.visitor_pass(200, 250, 2.4),
        "basket": draw.basket(200, 380, 2.6),
        "broom": draw.broom(200, 440, 1.5),
        "camera": draw.camera(185, 440, 1.7),
        "token": draw.token(200, 250, 5),
        "clock": draw.clock(200, 250, 3.4),
        "bell": draw.bell(200, 260, 3),
        "strip": draw.strip(200, 250, ("#e0a526", "#8fc1d6", "#a8cfae"), 1.05),
        "thread": draw.thread(200, 220, ((-105, -30), (-35, 20), (35, -40), (105, 10)), 1.5),
        "desk": draw.desk(200, 410, [draw.lamps(0, -180, (True, None, False), 0.8)], 1.2),
        "page": draw.page(200, 250, 2.1),
        "suitcase": draw.suitcase(200, 380, 1.1, [draw.reel(-60, -120, 0.7), draw.ticket(40, -140, scale=0.7)]),
        "plug": draw.plug(190, 230, 2.2),
        "blueprint": draw.blueprint(200, 250, 1.4),
        "hall": draw.hall(200, 350, 1.2),
        "checklist": draw.checklist(200, 250, (True, True, None, False), 1.7),
        "form": draw.form(200, 250, 1.7),
        "coat": draw.coat(200, 130, 1.6),
        "picture": draw.picture(200, 250, [draw.snail(0, 60, 1.4)], 0.95),
        "lamps": draw.lamps(200, 250, (True, True, None, False), 1.2),
    }
    for name, (shown, look) in PROPS.items():
        write(
            root / f"cards/props/{name}.md",
            f"---\ntype: prop\nid: {name}\nname: {shown}\nstatus: ready\nrefs: []\n---\n\n# {shown}\n\n| Form | Where | Description |\n|---|---|---|\n"
            f"| usual | every film | {look} |\n",
        )
        write(
            root / f"cards/kit/{name}.svg",
            draw.svg(draw.flat(0, 0, 400, 500, "#f3ead2"), pictures[name], width=400, height=500),
        )
    write(
        root / f"cards/styles/{STYLE}.md",
        f'---\ntype: style\nid: {STYLE}\nstatus: ready\naspect: "4:3"\nfps: 24\n---\n\n# Ink and flat colour\n\n## Style tokens (compiled into every shot)\n\n'
        "> bold dark ink outlines, flat warm colours, simple rounded shapes, a cosy small film studio\n\n## Negative terms\n\n> photorealism, gradients, logos, watermark\n",
    )
    write(
        root / "cards/rules/ip-blocklist.md",
        "---\ntype: rules\nid: ip-blocklist\n---\n\n# Blocklist\n\nWords that must never reach a prompt: other people's characters and brands.\n\n"
        "- Wallace and Gromit\n- Pixar\n- Disney\n- Wall-E\n",
    )


def render(svgs: dict[str, str], folder: Path) -> None:
    for name, text in svgs.items():
        write(folder / f"{name}.svg", text)
    subprocess.run(["node", str(HERE / "shoot.cjs"), str(folder)], check=True)


def pencil(png: Path, target: Path) -> None:
    """The storyboard's sketch: the drawing's ink lines on paper, with a hint of its shades."""
    grey = Image.open(png).convert("L")
    page = grey.point(lambda value: 70 if value < 60 else 214 + value * 34 // 255).convert("RGB")
    target.parent.mkdir(parents=True, exist_ok=True)
    page.save(target, "JPEG", quality=82)


def main() -> None:
    root, module = Path(sys.argv[1]).resolve(), sys.argv[2]
    sys.path.insert(0, str(HERE / "stories"))
    story = importlib.import_module(module).STORY
    film = root / "films" / story["film"]
    cards(root)
    for folder in ("scenes", "sketches", "book"):
        shutil.rmtree(film / folder, ignore_errors=True)
    scenes, svgs = [], {}
    for order, scene in enumerate(story["scenes"], 1):
        number, first = str(order), scene["panels"][0]
        base = f"{order:02}-" + "-".join("".join(c if c.isalnum() else " " for c in scene["title"].lower()).split())
        said = [line for panel in scene["panels"] for line in panel.get("dialogue", [])]
        dialogue = "\n".join(f"- {who.capitalize()}: {line} ({gloss})" for who, line, gloss in said) or "No lines."
        action = "\n".join(f"- {panel['shot']}" for panel in scene["panels"])
        write(
            film / "scenes" / f"{base}.md",
            f'---\ntype: scene\nfilm: {film.name}\nscene: "{number}"\ntitle: "{scene["title"]}"\nlayer: reality\norder: {order}\n'
            f'character: "[[{first["characters"][0]}]]"\nprop: "[[{scene["prop"]}]]"\nstyle: "[[{STYLE}]]"\nsketch: ../sketches/{base}.jpg\nstatus: ready\n---\n\n'
            f"# Scene {number} · {scene['title']}\n\n![Scene {number}](../sketches/{base}.jpg)\n\n## Action\n\n{action}\n\n## Dialogue\n\n{dialogue}\n",
        )
        panels = []
        for index, panel in enumerate(scene["panels"], 1):
            name = f"{number}-p{index}"
            svgs[name] = draw.svg(*panel["draw"])
            panels.append(
                {
                    "id": name,
                    "narration": panel["narration"],
                    "dialogue": [
                        {"speaker": who.capitalize(), "line": line, "gloss": gloss}
                        for who, line, gloss in panel.get("dialogue", [])
                    ],
                    "shot": panel["shot"],
                    "characters": panel["characters"],
                    "props": [{"id": prop, "form": "usual"} for prop in panel.get("props", [])],
                }
            )
            if notes := planning_notes(panel["narration"]):
                raise SystemExit(f"{name}: planning words {notes}")
        scenes.append({"scene": number, "title": scene["title"], "layer": "reality", "panels": panels, "base": base})
    preview = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(tempfile.mkdtemp())
    preview.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        render(svgs, Path(folder))
        for scene in scenes:
            pencil(Path(folder) / f"{scene['panels'][0]['id']}.png", film / "sketches" / f"{scene['base']}.jpg")
        for name in svgs:
            Image.open(Path(folder) / f"{name}.png").save(preview / f"{story['film']}-{name}.png")
    for name, text in svgs.items():
        write(film / "book" / "illustrations" / f"{name}.svg", text)
    loaded = load_film(film)
    for scene, read in zip(scenes, loaded.scenes, strict=True):
        validate_panels(read, {"panels": scene["panels"]}, loaded, [])
    records = [
        SceneRecord(
            scene=s.scene,
            title=s.title,
            layer=s.layer,
            path=s.path,
            sketch=film / "sketches" / f"{s.path.stem}.jpg",
            character_id=s.character.strip("[]"),
            prop_id=s.prop.strip("[]"),
        )
        for s in loaded.scenes
    ]
    canvas = build_canvas(
        loaded,
        records,
        {name: card.path for name, card in loaded.cards.items()},
        title=story["title"],
        logline=story["logline"],
    )
    write(film / "story.canvas", json.dumps(canvas, ensure_ascii=False, indent=1) + "\n")
    clean = [{key: value for key, value in scene.items() if key != "base"} for scene in scenes]
    write(
        film / "book/script.json",
        json.dumps(
            {"film": film.name, "title": story["title"], "logline": story["logline"], "scenes": clean},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    write(film / "book/script.md", _render_markdown(story["title"], story["logline"], clean))
    write(
        film / "README.md",
        f"# {story['title']}\n\n{story['logline']}\n\n{story['lesson']}\n\nScenes: "
        + " · ".join(f"[{s['scene']}](scenes/{s['base']}.md)" for s in scenes)
        + "\n",
    )
    words = sum(
        len(p["narration"].split()) + sum(len(d["gloss"].split()) for d in p["dialogue"])
        for s in scenes
        for p in s["panels"]
    )
    print(
        f"{film.name}: {len(scenes)} scenes, {len(svgs)} panels, {words} words, about {words / 2.5 + len(svgs):.0f} s"
    )


if __name__ == "__main__":
    main()
