"""Writes the values of the chart that only Terraform knows.

terraform -chdir=infra/terraform output -json | python scripts/helm_values.py deploy/helm/values-eks.yaml
"""

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

HEAD = "# Made by scripts/helm_values.py from Terraform's outputs. Write your own values in another file.\n"


class Output(BaseModel):
    """One output, as `terraform output -json` writes it."""

    value: Any


class Repositories(BaseModel):
    model_config = ConfigDict(str_min_length=1)

    api: str
    worker: str
    frontend: str


class Outputs(BaseModel):
    model_config = ConfigDict(str_min_length=1)

    aws_region: str
    s3_bucket_name: str
    app_service_account_name: str
    ecr_repository_urls: Repositories


def helm_values(terraform_json: str) -> dict[str, Any]:
    """Raises ValidationError when an output is missing: the infrastructure isn't there, or isn't this one."""
    written = TypeAdapter(dict[str, Output]).validate_json(terraform_json)
    outputs = Outputs.model_validate({name: output.value for name, output in written.items()})
    return {
        "images": {name: {"repository": url} for name, url in outputs.ecr_repository_urls},
        "serviceAccount": {"name": outputs.app_service_account_name},
        "storage": {"bucket": outputs.s3_bucket_name, "region": outputs.aws_region},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", type=Path)
    target: Path = parser.parse_args().target
    try:
        values = helm_values(sys.stdin.read())
    except ValidationError as error:
        missing = ", ".join(".".join(map(str, problem["loc"])) or "everything" for problem in error.errors())
        sys.exit(f"Terraform's outputs are not complete: {missing}. Has `terraform apply` run?")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(HEAD + yaml.safe_dump(values), encoding="utf-8")


if __name__ == "__main__":
    main()
