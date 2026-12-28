"""Rules for the files that start the studio on one computer. CI starts it, too, and makes a film there."""

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).parents[1]
SERVICES: dict[str, Any] = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]


def test_only_this_computer_reaches_a_port() -> None:
    ports = [port for service in SERVICES.values() for port in service.get("ports", [])]
    assert ports
    assert [port for port in ports if not port.startswith("127.0.0.1:")] == []


def test_nobody_has_more_rights_than_a_plain_user() -> None:
    assert {name for name, service in SERVICES.items() if service.get("cap_drop") != ["ALL"]} == set()


def test_everything_that_stays_up_comes_back_after_a_restart() -> None:
    assert {name for name, service in SERVICES.items() if service.get("restart") != "unless-stopped"} == {"migrate"}


def test_the_proxy_never_asks_for_a_clip_twice_by_itself() -> None:
    """Each time is paid. Left alone, LiteLLM tries three times."""
    proxy = yaml.safe_load((ROOT / "deploy/helm/ai-video-studio/files/litellm.yaml").read_text(encoding="utf-8"))
    assert proxy["router_settings"]["num_retries"] == 0


def test_compose_shares_host_anchor() -> None:
    assert SERVICES["api"]["environment"]["STUDIO_ALLOWED_HOSTS"] == SERVICES["frontend"]["environment"]["STUDIO_HOSTS"]
