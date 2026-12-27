"""The API's description, for whoever writes a client. `python -m studio.api.contract` writes it again."""

import json
from pathlib import Path

from studio.api.app import create_app
from studio.container import open_container
from studio.settings import Settings
from studio.worker.inline import InlineDispatcher

CONTRACT = Path("contracts/openapi.json")


def render_contract() -> str:
    with open_container(Settings(database_url="sqlite://"), {}, InlineDispatcher()) as container:
        return json.dumps(create_app(container).openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(render_contract(), encoding="utf-8")
