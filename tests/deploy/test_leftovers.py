"""What `scripts/eks-leftovers.sh` deletes, and what it leaves alone. AWS and Terraform are stand-ins."""

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts/eks-leftovers.sh"
OURS = {"Application": "studio", "ManagedBy": "Terraform"}
ALL = {"aws_eks_cluster": ["studio"], "aws_eks_node_group": ["studio:default"], "aws_subnet": ["subnet-1", "subnet-2"]}

type Cluster = dict[str, object] | str
"""What AWS says of it, or the error."""
type Clean = Callable[[dict[str, list[str]], Cluster], tuple[int, list[str]]]


@pytest.fixture
def clean(tmp_path: Path) -> Clean:
    def run(state: dict[str, list[str]], cluster: Cluster) -> tuple[int, list[str]]:
        known = [{"type": kind, "values": {"id": name}} for kind, names in state.items() for name in names]
        written = {"values": {"root_module": {"resources": known}}} if known else {"format_version": "1.0"}
        (tmp_path / "state").write_text(json.dumps(written), encoding="utf-8")
        there = isinstance(cluster, dict)
        (tmp_path / "cluster").write_text(json.dumps(cluster) if there else str(cluster), encoding="utf-8")
        aws = f"""case "$1 $2" in
"eks describe-cluster") cat {tmp_path}/cluster; exit {0 if there else 254} ;;
"eks list-nodegroups") echo default ;;
"ec2 describe-subnets") printf 'subnet-1\\tsubnet-2\\n' ;;
*) echo "$*" >> {tmp_path}/diary ;;
esac"""
        for name, does in {"aws": aws, "terraform": f"cat {tmp_path}/state"}.items():
            (tmp_path / name).write_text(f"#!/bin/bash\n{does}\n", encoding="utf-8")
            (tmp_path / name).chmod(0o755)
        (tmp_path / "diary").write_text("", encoding="utf-8")
        outside = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "AWS_REGION": "us-west-2", "APP_NAME": "studio"}
        done = subprocess.run([str(SCRIPT)], env=outside, capture_output=True, check=False)  # noqa: S603  # our own script
        return done.returncode, (tmp_path / "diary").read_text(encoding="utf-8").splitlines()

    return run


def test_what_terraform_knows_is_left_to_terraform(clean: Clean) -> None:
    assert clean(ALL, {"status": "ACTIVE", "tags": OURS}) == (0, [])


@pytest.mark.parametrize("status", ["CREATING", "ACTIVE"])
def test_what_a_cancelled_run_left_goes_in_the_order_that_aws_allows(clean: Clean, status: str) -> None:
    code, did = clean({"aws_vpc": ["vpc-1"]}, {"status": status, "tags": OURS})
    assert code == 0
    assert did == [
        *(["eks wait cluster-active --name studio"] if status == "CREATING" else []),
        "eks delete-nodegroup --cluster-name studio --nodegroup-name default",
        "eks wait nodegroup-deleted --cluster-name studio --nodegroup-name default",
        "eks delete-cluster --name studio",
        "eks wait cluster-deleted --name studio",
        "ec2 delete-subnet --subnet-id subnet-1",
        "ec2 delete-subnet --subnet-id subnet-2",
    ]


def test_without_a_cluster_only_the_subnets_go(clean: Clean) -> None:
    code, did = clean({}, "An error occurred (ResourceNotFoundException): No cluster found")
    assert (code, len(did)) == (0, 2)


@pytest.mark.parametrize("cluster", [{"status": "ACTIVE", "tags": {}}, "An error occurred (AccessDenied)"])
def test_nothing_goes_when_it_is_not_sure(clean: Clean, cluster: Cluster) -> None:
    assert clean({}, cluster) == (1, [])
