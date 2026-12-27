"""Rules for the infrastructure that need no Terraform. `infra/terraform/tests` has those that do, and CI runs them."""

import re
from pathlib import Path

FOLDER = Path(__file__).parents[2] / "infra/terraform"
FILES = "\n".join(file.read_text(encoding="utf-8") for file in sorted(FOLDER.glob("*.tf")))


def test_it_costs_no_more_than_it_must_and_leaves_the_app_to_helm() -> None:
    """See "Never in scope" in docs/design.md. The database and the queue are in the cluster."""
    kinds = set(re.findall(r'^resource "(\w+)"', FILES, re.MULTILINE))
    assert "aws_eks_cluster" in kinds
    unwanted = (
        "aws_nat_gateway",
        "aws_db_",
        "aws_rds_",
        "aws_elasticache_",
        "aws_iam_access_key",
        "helm_",
        "kubernetes_",
    )
    assert [kind for kind in kinds if kind.startswith(unwanted)] == []


def test_every_variable_and_output_says_what_it_is() -> None:
    blocks = re.findall(r'^(?:variable|output) "(\w+)" \{\n(.*?)^\}', FILES, re.MULTILINE | re.DOTALL)
    assert blocks
    assert [name for name, body in blocks if not re.search(r'^  description = "\S', body, re.MULTILINE)] == []
