"""What `terraform destroy` asks before it touches the bucket. The AWS command line is a stand-in."""

import os
import subprocess
from pathlib import Path

import pytest

GUARD = Path(__file__).parents[2] / "infra/terraform/bucket-guard.sh"


def ask(folder: Path, aws: str, force: str = "false") -> subprocess.CompletedProcess[str]:
    stand_in = folder / "aws"
    stand_in.write_text(f"#!/bin/sh\n{aws}\n", encoding="utf-8")
    stand_in.chmod(0o755)
    outside = {"PATH": f"{folder}:{os.environ['PATH']}", "BUCKET": "films", "REGION": "eu-west-1", "FORCE": force}
    return subprocess.run([str(GUARD)], env=outside, capture_output=True, text=True, check=False)  # noqa: S603  # our own script


def test_a_bucket_with_films_stops_it(tmp_path: Path) -> None:
    answer = ask(tmp_path, "echo runs/1/film.mp4")
    assert answer.returncode == 1
    assert "films still has files" in answer.stderr


def test_an_empty_bucket_goes(tmp_path: Path) -> None:
    assert ask(tmp_path, "echo None").returncode == 0


def test_a_lab_goes_with_its_films(tmp_path: Path) -> None:
    assert ask(tmp_path, "echo nobody should ask >&2; exit 1", force="true").returncode == 0


@pytest.mark.parametrize("trouble", ["exit 255", "exit 127"])
def test_it_stops_when_nobody_can_tell(tmp_path: Path, trouble: str) -> None:
    assert ask(tmp_path, trouble).returncode != 0
