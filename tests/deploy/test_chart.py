"""What the chart promises, read from the objects that Kubernetes would be given."""

from typing import Any

import pytest

from studio.artifacts.s3 import S3ArtifactStore, make_s3_client
from tests.deploy.conftest import Objects, Refused, Render

pytestmark = pytest.mark.helm


def pods(objects: Objects) -> dict[str, Any]:
    kinds = {"Deployment", "StatefulSet", "Job"}
    return {name: thing["spec"]["template"]["spec"] for (kind, name), thing in objects.items() if kind in kinds}


def containers(pod: Any) -> list[Any]:
    return [*pod.get("initContainers", []), *pod["containers"]]


def environment(pod: Any) -> dict[str, Any]:
    return {entry["name"]: entry.get("value", entry.get("valueFrom")) for entry in pod["containers"][0]["env"]}


def test_the_whole_studio_is_in_one_namespace_and_nobody_outside_reaches_it(render: Render) -> None:
    objects = render()
    names = {"studio-api", "studio-worker", "studio-frontend", "studio-postgres", "studio-redis", "studio-migrate-1"}
    assert set(pods(objects)) == names
    services = {
        name: thing["spec"].get("type", "ClusterIP") for (kind, name), thing in objects.items() if kind == "Service"
    }
    assert set(services.values()) == {"ClusterIP"}
    assert not [kind for kind, _ in objects if kind in {"Ingress", "Secret", "PodDisruptionBudget"}]


@pytest.mark.parametrize("values", ["default", "external"])
def test_no_pod_has_more_rights_than_a_plain_user(render: Render, values: str) -> None:
    for name, pod in pods(render(values)).items():
        assert pod["securityContext"]["runAsNonRoot"], name
        assert pod["securityContext"]["seccompProfile"] == {"type": "RuntimeDefault"}, name
        assert pod["automountServiceAccountToken"] is False, name
        for container in containers(pod):
            allowed = container["securityContext"]
            assert allowed["readOnlyRootFilesystem"], name
            assert not allowed["allowPrivilegeEscalation"], name
            assert allowed["capabilities"] == {"drop": ["ALL"]}, name
            assert {"requests", "limits"} <= container["resources"].keys(), name


@pytest.mark.parametrize("values", ["default", "external"])
def test_passwords_and_keys_are_only_named(render: Render, values: str) -> None:
    for name, pod in pods(render(values)).items():
        for container in containers(pod):
            for entry in container.get("env", []):
                secret = any(word in entry["name"] for word in ("PASSWORD", "TOKEN", "KEY"))
                assert not (secret and "value" in entry), (name, entry["name"])


def test_a_worker_gets_the_time_it_needs_to_stop_and_a_disk_that_is_not_endless(render: Render) -> None:
    worker = pods(render(worker__graceSeconds=100))["studio-worker"]
    assert environment(worker)["STUDIO_WORKER_GRACE_SECONDS"] == "100"
    assert worker["terminationGracePeriodSeconds"] == 130
    assert worker["volumes"] == [{"name": "scratch", "emptyDir": {"sizeLimit": "4Gi"}}]
    assert worker["containers"][0]["resources"]["limits"] == {"cpu": "2", "memory": "2Gi"}


def test_the_page_may_play_films_from_the_address_that_links_have(
    render: Render, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    for region in ("eu-west-1", "us-east-1"):
        page = pods(render(storage__region=region))["studio-frontend"]
        origin = environment(page)["STUDIO_STORAGE_ORIGIN"]
        link = S3ArtifactStore(make_s3_client(region, None), "studio-files").presign_get("runs/1/film.mp4", 60)
        assert link.startswith(f"{origin}/")


def test_a_new_worker_waits_until_an_old_one_has_made_room(render: Render) -> None:
    worker = render()["Deployment", "studio-worker"]
    assert worker["spec"]["strategy"]["rollingUpdate"] == {"maxSurge": 0, "maxUnavailable": 1}


def test_an_old_api_stays_until_a_new_one_is_ready(render: Render) -> None:
    api = render(api__replicas=4)["Deployment", "studio-api"]
    assert api["spec"]["strategy"]["rollingUpdate"] == {"maxSurge": 1, "maxUnavailable": 0}


def test_the_api_and_the_worker_share_the_account_that_reaches_the_bucket(render: Render) -> None:
    objects = render(serviceAccount__name="films")
    assert ("ServiceAccount", "films") in objects
    users = {name for name, pod in pods(objects).items() if pod.get("serviceAccountName") == "films"}
    assert users == {"studio-api", "studio-worker"}


def test_a_database_and_a_queue_outside_replace_those_inside(render: Render) -> None:
    objects = render("external")
    assert not {"studio-postgres", "studio-redis"} & pods(objects).keys()
    for name in ("studio-api", "studio-worker"):
        known = environment(pods(objects)[name])
        assert known["STUDIO_DATABASE_URL"] == {"secretKeyRef": {"name": "studio-database", "key": "url"}}
        assert known["STUDIO_REDIS_URL"] == {"secretKeyRef": {"name": "studio-redis", "key": "url"}}


def test_only_the_studio_reaches_its_database_queue_and_proxy(render: Render) -> None:
    objects = {**render("external"), **render()}
    allowed = {
        name: {
            sender["podSelector"]["matchLabels"]["app.kubernetes.io/component"]
            for rule in thing["spec"]["ingress"]
            for sender in rule["from"]
        }
        for (kind, name), thing in objects.items()
        if kind == "NetworkPolicy"
    }
    assert allowed == {
        "studio-api": {"frontend"},
        "studio-postgres": {"api", "worker", "migrate"},
        "studio-redis": {"api", "worker"},
        "studio-litellm": {"api", "worker"},
    }


def test_two_of_a_kind_never_leave_together(render: Render) -> None:
    objects = render("external")
    names = {name for kind, name in objects if kind == "PodDisruptionBudget"}
    assert names == {"studio-api", "studio-worker", "studio-frontend"}


def test_a_load_balancer_lets_in_only_the_networks_that_are_named(render: Render) -> None:
    public = {"auth__existingSecret": "studio-auth", "frontend__service__type": "LoadBalancer"}
    everybody = render(**public)["Service", "studio-frontend"]["spec"]
    assert everybody["type"] == "LoadBalancer"
    assert "loadBalancerSourceRanges" not in everybody
    some = render(**public, frontend__service__allowedCidrs=["203.0.113.7/32"])
    assert some["Service", "studio-frontend"]["spec"]["loadBalancerSourceRanges"] == ["203.0.113.7/32"]


def test_the_ingress_name_is_one_that_the_studio_answers_to(render: Render) -> None:
    objects = render("external")
    assert objects["Ingress", "studio"]["spec"]["rules"][0]["host"] == "studio.example.com"
    names = environment(pods(objects)["studio-frontend"])["STUDIO_HOSTS"]
    assert names.split() == ["localhost", "127.0.0.1", "studio.example.com"]
    assert environment(pods(objects)["studio-api"])["STUDIO_ALLOWED_HOSTS"] == names


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"externalDatabase__enabled": True}, "choose one database"),
        ({"inClusterPostgres__enabled": False}, "choose one database"),
        ({"inClusterRedis__enabled": False}, "choose one queue"),
        ({"inClusterPostgres__existingSecret": ""}, "inClusterPostgres.existingSecret is missing"),
        ({"litellmProxy__enabled": True}, "litellmProxy.existingSecret is missing"),
        ({"storage__bucket": ""}, "storage.bucket is missing"),
        ({"storage__region": ""}, "storage.region is missing"),
        ({"images__api__repository": ""}, "images.api.repository is missing"),
        ({"ingress__enabled": True}, "ingress.host is missing"),
        ({"ingress__enabled": True, "ingress__host": "films.example"}, "auth.existingSecret is missing"),
        ({"frontend__service__type": "LoadBalancer"}, "auth.existingSecret is missing"),
        ({"api__replica": 2}, "additional properties 'replica' not allowed"),
        ({"images__tag": 1234567}, "got number, want string"),
    ],
)
def test_values_that_can_not_work_stop_with_a_reason(render: Render, changes: dict[str, object], reason: str) -> None:
    with pytest.raises(Refused, match=reason):
        render(**changes)
