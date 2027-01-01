"""The commands that `scripts/eks.sh` gives. Terraform, Docker, Helm and kubectl are stand-ins that write them down."""

import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts/eks.sh"
OUTPUTS = {
    "app_namespace": "films",
    "ecr_login_command": "docker login registry",
    "kubeconfig_command": "aws eks update-kubeconfig --name cluster",
    "ecr_repository_urls": json.dumps({name: f"registry/{name}" for name in ("api", "worker", "frontend")}),
}
VOLUMES = {
    "items": [
        {"metadata": {"name": f"pv-{namespace}"}, "spec": {"claimRef": {"namespace": namespace}}}
        for namespace in ("films", "others")
    ]
}


class Eks:
    def __init__(self, folder: Path) -> None:
        self.folder, self.diary = folder, folder / "diary"
        self.diary.touch()
        self.outputs(OUTPUTS)
        (folder / "volumes").write_text(json.dumps(VOLUMES), encoding="utf-8")
        for name in ("helm", "aws"):
            self.stand_in(name, "")
        self.stand_in("docker", '[ "$1" != manifest ]')  # no image is there yet
        self.stand_in("kubectl", f'[ "$1" != get ] || cat {folder}/volumes')

    def stand_in(self, name: str, does: str) -> None:
        program = self.folder / name
        program.write_text(f'#!/bin/bash\necho "{name} $*" >> {self.diary}\n{does}\n', encoding="utf-8")
        program.chmod(0o755)

    def outputs(self, outputs: dict[str, str]) -> None:
        answers = "\n".join(f"{name}) echo '{value}' ;;" for name, value in outputs.items())
        self.stand_in("terraform", f'case "${{@: -1}}" in\n{answers}\n*) exit 1 ;;\nesac')

    def run(self, command: str, tag: str = "v1", **more: str) -> tuple[int, list[str]]:
        outside = {"PATH": f"{self.folder}:{os.environ['PATH']}", "TAG": tag, **more}
        done = subprocess.run([str(SCRIPT), command], env=outside, capture_output=True, check=False)  # noqa: S603  # our own script
        said = self.diary.read_text(encoding="utf-8").splitlines()
        self.told = done.stderr.decode()
        return done.returncode, [line for line in said if not line.startswith("terraform")]


@pytest.fixture
def eks(tmp_path: Path) -> Eks:
    return Eks(tmp_path)


def test_push_sends_each_image_to_its_own_registry(eks: Eks) -> None:
    code, said = eks.run("push")
    assert code == 0
    assert said[0] == "docker login registry"
    assert [line for line in said if " push " in line] == [
        f"docker push registry/{n}:v1" for n in ("api", "worker", "frontend")
    ]
    built = [line for line in said if " build " in line]
    assert len(built) == 3
    assert all("--platform linux/amd64" in line for line in built)


def test_push_leaves_an_image_alone_that_is_there(eks: Eks) -> None:
    eks.stand_in("docker", "")
    code, said = eks.run("push")
    assert code == 0
    assert not [line for line in said if " push " in line or " build " in line]


def test_push_refuses_code_that_is_in_no_commit(eks: Eks) -> None:
    eks.stand_in("git", '[ "$1" = rev-parse ] && echo 0123456789ab || echo "?? src/studio/new.py"')
    code, said = eks.run("push", tag="")
    assert code == 1
    assert "src/studio/new.py" in eks.told
    assert not [line for line in said if line.startswith("docker")]


def test_deploy_installs_what_was_pushed_where_the_role_is(eks: Eks) -> None:
    code, (said,) = eks.run("deploy")
    assert code == 0
    assert "--namespace films" in said
    assert "--set-string images.tag=v1" in said


def test_a_public_studio_learns_the_address_that_aws_gives_it(eks: Eks) -> None:
    """AWS makes the address up while Helm installs, so the studio hears of it in a second round."""
    eks.stand_in("helm", f"touch {eks.folder}/installed")
    eks.stand_in("kubectl", f"[ ! -e {eks.folder}/installed ] || printf studio.elb.amazonaws.com")
    code, said = eks.run("deploy", PUBLIC="yes", ALLOWED_CIDRS="203.0.113.7/32, 198.51.100.0/24")
    assert code == 0
    first, second = (line for line in said if line.startswith("helm"))
    for line in (first, second):
        assert "--values deploy/helm/public.yaml" in line
        assert "--set frontend.service.allowedCidrs={203.0.113.7/32,198.51.100.0/24}" in line
    assert "frontend.hosts" not in first
    assert "--set frontend.hosts={localhost,127.0.0.1,studio.elb.amazonaws.com}" in second

    code, said = eks.run("deploy", PUBLIC="yes")
    assert code == 0
    assert len([line for line in said if line.startswith("helm")]) == 3, "the address is known by now"


def test_undeploy_waits_for_its_own_disks_only(eks: Eks) -> None:
    code, said = eks.run("undeploy")
    assert code == 0
    assert said[0].startswith("helm uninstall studio --namespace films")
    assert said[-1] == "kubectl wait persistentvolume --for=delete --timeout=5m pv-films"


@pytest.mark.parametrize("command", ["connect", "push", "deploy", "undeploy"])
def test_nothing_happens_before_there_is_a_cluster(eks: Eks, command: str) -> None:
    eks.outputs({})
    assert eks.run(command) == (1, [])


def test_an_unknown_command_is_told_the_known_ones(eks: Eks) -> None:
    assert eks.run("destroy") == (2, [])
