"""The way from Terraform to the chart, by the command that the runbook uses."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

SCRIPT = Path(__file__).parents[2] / "scripts/helm_values.py"
REGISTRY = "123456789012.dkr.ecr.eu-west-1.amazonaws.com/ai-video-studio"
OUTPUTS: dict[str, Any] = {
    "aws_region": "eu-west-1",
    "s3_bucket_name": "ai-video-studio-artifacts-123456789012",
    "app_service_account_name": "ai-video-studio",
    "ecr_repository_urls": {name: f"{REGISTRY}/{name}" for name in ("api", "worker", "frontend")},
    "cluster_name": "ai-video-studio",
}


def write(outputs: dict[str, Any], to: Path) -> subprocess.CompletedProcess[str]:
    """As `terraform output -json` gives them."""
    given = json.dumps(
        {name: {"sensitive": False, "type": "string", "value": value} for name, value in outputs.items()}
    )
    command = [sys.executable, str(SCRIPT), str(to)]
    return subprocess.run(command, input=given, capture_output=True, text=True, check=False)  # noqa: S603  # our own script


def test_the_chart_gets_what_only_terraform_knows(tmp_path: Path) -> None:
    values = tmp_path / "helm" / "values-eks.yaml"
    assert write(OUTPUTS, values).returncode == 0
    assert yaml.safe_load(values.read_text(encoding="utf-8")) == {
        "images": {name: {"repository": f"{REGISTRY}/{name}"} for name in ("api", "worker", "frontend")},
        "serviceAccount": {"name": "ai-video-studio"},
        "storage": {"bucket": "ai-video-studio-artifacts-123456789012", "region": "eu-west-1"},
    }


@pytest.mark.parametrize("name", ["aws_region", "s3_bucket_name", "app_service_account_name", "ecr_repository_urls"])
def test_an_output_that_is_missing_or_empty_is_named(tmp_path: Path, name: str) -> None:
    values = tmp_path / "values-eks.yaml"
    for outputs in ({key: value for key, value in OUTPUTS.items() if key != name}, OUTPUTS | {name: ""}):
        answer = write(outputs, values)
        assert (answer.returncode, name in answer.stderr) == (1, True)
        assert not values.exists()


def test_without_an_infrastructure_nothing_is_written(tmp_path: Path) -> None:
    """Terraform says `{}` before the first apply."""
    assert write({}, tmp_path / "values-eks.yaml").returncode == 1
    assert list(tmp_path.iterdir()) == []
