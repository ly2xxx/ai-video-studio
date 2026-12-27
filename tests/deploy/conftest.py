import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

CHART = Path(__file__).parents[2] / "deploy/helm/ai-video-studio"

type Objects = dict[tuple[str, str], Any]
"""What Kubernetes would be given, by kind and name."""


class Refused(Exception):
    """The chart stopped, and says why."""


type Render = Callable[..., Objects]


@pytest.fixture(scope="session")
def render() -> Render:
    helm = shutil.which("helm")
    if not helm:
        pytest.skip("there is no helm")

    def render(values: str = "default", **changes: object) -> Objects:
        """`changes` are values by their path: `worker__replicas=2`."""
        settings = [f"--set-json={path.replace('__', '.')}={json.dumps(value)}" for path, value in changes.items()]
        file = CHART / f"ci/{values}-values.yaml"
        command = [helm, "template", "studio", str(CHART), "--kube-version=1.37.0", f"--values={file}", *settings]
        done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603  # our own chart
        if done.returncode:
            raise Refused(done.stderr)
        objects = [thing for thing in yaml.safe_load_all(done.stdout) if thing]
        return {(thing["kind"], thing["metadata"]["name"]): thing for thing in objects}

    return render
