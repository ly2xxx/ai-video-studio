"""The storage that the settings ask for, and its bucket."""

from typing import TYPE_CHECKING

import pytest

from studio.artifacts import InMemoryArtifactStore
from studio.artifacts.ensure_bucket import ensure_bucket, main
from studio.artifacts.factory import make_artifact_store
from studio.artifacts.s3 import S3ArtifactStore
from studio.settings import Settings
from tests.artifacts.conftest import BUCKET

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


@pytest.mark.usefixtures("s3")
def test_links_have_the_address_that_a_browser_reaches() -> None:
    def link(**settings: object) -> str:
        chosen = Settings.model_validate({"database_url": "sqlite://", "s3_bucket": BUCKET} | settings)
        return make_artifact_store(chosen).presign_get("runs/1/a", 60).partition("?")[0]

    assert link(s3_region="eu-west-2") == "https://studio.s3.eu-west-2.amazonaws.com/runs/1/a"
    assert link(s3_region="us-east-1") == "https://studio.s3.us-east-1.amazonaws.com/runs/1/a"
    inside, outside = "http://minio:9000", "http://localhost:9000"
    assert link(s3_endpoint_url=inside, s3_public_endpoint_url=outside) == "http://localhost:9000/studio/runs/1/a"


def test_without_a_bucket_files_stay_in_memory(caplog: pytest.LogCaptureFixture) -> None:
    assert isinstance(make_artifact_store(Settings(database_url="sqlite://")), InMemoryArtifactStore)
    assert "STUDIO_S3_BUCKET is not set" in caplog.text


def test_a_bucket_on_aws_needs_its_region(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("AWS_DEFAULT_REGION", "AWS_REGION", "AWS_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", "/nowhere")
    with pytest.raises(ValueError, match="needs its region"):
        make_artifact_store(Settings(database_url="sqlite://", s3_bucket=BUCKET))


@pytest.mark.parametrize("empty", ["", "  "])
def test_an_empty_setting_is_none(monkeypatch: pytest.MonkeyPatch, empty: str) -> None:
    names = ("s3_bucket", "s3_region", "s3_endpoint_url", "s3_public_endpoint_url")
    for name in names:
        monkeypatch.setenv(f"STUDIO_{name.upper()}", empty)
    settings = Settings(database_url="sqlite://")
    assert [getattr(settings, name) for name in names] == [None] * 4


def test_the_bucket_is_made_once(s3: "S3Client") -> None:
    assert [ensure_bucket(s3, "new"), ensure_bucket(s3, "new")] == [True, False]
    S3ArtifactStore(s3, "new").check()


@pytest.mark.parametrize("missing", ["STUDIO_S3_BUCKET", "STUDIO_S3_ENDPOINT_URL"])
def test_the_command_is_for_a_storage_that_is_not_aws(
    s3: "S3Client", monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    settings = {
        "STUDIO_DATABASE_URL": "sqlite://",
        "STUDIO_S3_BUCKET": "films",
        "STUDIO_S3_ENDPOINT_URL": "https://s3.us-east-1.amazonaws.com",  # where moto listens
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    main()
    main()
    assert capsys.readouterr().out == "bucket films: made\nbucket films: was there\n"
    assert "films" in [bucket["Name"] for bucket in s3.list_buckets()["Buckets"]]

    monkeypatch.delenv(missing)
    with pytest.raises(SystemExit, match="set STUDIO_S3_BUCKET and STUDIO_S3_ENDPOINT_URL"):
        main()
