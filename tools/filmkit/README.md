# Film kit

Each piece of the studio has a short teaching film in [`films/`](../../films). A film starts as one Python module in
`stories/`: its scenes, words and pictures. `build.py` turns it into what the
[VDLC films engine](https://github.com/ly2xxx/.vdlc-films) reads: the storyboard, the cards of the cast, the script and one drawing for each panel.

```bash
git clone https://github.com/ly2xxx/.vdlc-films <engine>
python -m venv <venv> && <venv>/bin/pip install -r <engine>/requirements.txt
PYTHONPATH=<engine> <venv>/bin/python tools/filmkit/build.py . s001_ticket_with_boxes <folder for previews>
```

It needs Node.js with Playwright and Chromium for the previews. The words and pictures are this project's own.

| File | What it does |
| :-- | :-- |
| `draw.py` | the cast, the props and the rooms, as plain SVG shapes; people follow the cartoon engine's template, so they can move |
| `build.py` | a story module → `films/<film>/` and `cards/` |
| `shoot.cjs` | SVG files → PNG previews, used for the storyboard's pencil sketches |
