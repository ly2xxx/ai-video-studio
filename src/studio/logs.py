"""What the studio's processes write down."""

import logging


def start_logging() -> None:
    logging.basicConfig(level=logging.INFO)
    # It writes every address it asks for, and a signed link lets anybody in who can read it.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
