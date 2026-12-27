"""What only S3 can get wrong."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from botocore.stub import Stubber

from studio.artifacts import ArtifactStoreUnavailable
from studio.artifacts.s3 import S3ArtifactStore, make_s3_client
from tests.artifacts.conftest import BUCKET

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def test_more_keys_than_one_answer_holds(s3: "S3Client") -> None:
    store = S3ArtifactStore(s3, BUCKET)
    keys = [f"tmp/1/{number:04}" for number in range(1001)]
    for key in keys:
        store.put(key, b"", "text/plain")
    assert store.list_keys("tmp/1/") == keys
    store.delete(keys)
    assert store.list_keys("tmp/1/") == []


def test_a_file_that_s3_did_not_delete_is_told(s3: "S3Client") -> None:
    with Stubber(s3) as answers:
        kept = {"Key": "tmp/1/a", "Code": "AccessDenied", "Message": "no"}
        answers.add_response("delete_objects", {"Errors": [kept]})
        with pytest.raises(ArtifactStoreUnavailable, match="can't delete 'tmp/1/a': AccessDenied"):
            S3ArtifactStore(s3, BUCKET).delete(["tmp/1/a"])


def test_a_refusal_tells_its_code_and_no_key_id(s3: "S3Client") -> None:
    with Stubber(s3) as answers:
        answers.add_client_error("put_object", "InvalidAccessKeyId", "AKIASECRET is unknown", 403)
        with pytest.raises(ArtifactStoreUnavailable) as told:
            S3ArtifactStore(s3, BUCKET).put("runs/1/a", b"", "text/plain")
    assert str(told.value) == "can't store 'runs/1/a': InvalidAccessKeyId"
    assert told.value.__suppress_context__


def test_a_bucket_that_is_not_there(s3: "S3Client") -> None:
    store = S3ArtifactStore(s3, "another")
    with pytest.raises(ArtifactStoreUnavailable, match="can't find the bucket 'another': 404"):
        store.check()
    with pytest.raises(ArtifactStoreUnavailable, match="NoSuchBucket"):
        store.get("runs/1/a")


def test_a_bare_404_means_the_file_only_when_the_bucket_is_there(s3: "S3Client", tmp_path: Path) -> None:
    """What AWS answers to a `HEAD` in a bucket that is gone. Moto says `NoSuchBucket` instead."""
    store = S3ArtifactStore(s3, BUCKET)
    for ask in (lambda: store.exists("runs/1/a"), lambda: store.download_to("runs/1/a", tmp_path / "a")):
        with Stubber(s3) as answers:
            answers.add_client_error("head_object", "404", http_status_code=404)
            answers.add_client_error("head_bucket", "404", http_status_code=404)
            with pytest.raises(ArtifactStoreUnavailable, match="'runs/1/a': 404"):
                ask()


def test_a_refused_file_tells_its_code_too(s3: "S3Client", tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"a")
    with Stubber(s3) as answers:
        answers.add_client_error("put_object", "AccessDenied", "arn:aws:iam::1:role/studio may not", 403)
        with pytest.raises(ArtifactStoreUnavailable) as told:
            S3ArtifactStore(s3, BUCKET).put_file("runs/1/a", tmp_path / "a", "text/plain")
    assert str(told.value) == "can't store 'runs/1/a': AccessDenied"
    assert told.value.__suppress_context__


def test_a_download_that_breaks_off_leaves_the_old_file(s3: "S3Client", tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"old")
    with Stubber(s3) as answers:
        answers.add_response("head_object", {"ContentLength": 3, "ETag": "1"})
        answers.add_client_error("get_object", "SlowDown", http_status_code=503)
        with pytest.raises(ArtifactStoreUnavailable, match="can't read 'runs/1/a': SlowDown"):
            S3ArtifactStore(s3, BUCKET).download_to("runs/1/a", tmp_path / "a")
    assert [(file.name, file.read_bytes()) for file in tmp_path.iterdir()] == [("a", b"old")]


def test_a_probe_does_not_wait_like_a_transfer() -> None:
    def limits(*, patient: bool) -> tuple[float, int]:
        config: Any = make_s3_client("us-east-1", None, patient=patient).meta.config
        return config.connect_timeout + config.read_timeout, config.retries["total_max_attempts"]

    assert limits(patient=True) == (65, 3)
    assert limits(patient=False) == (5, 1)


def test_a_storage_that_does_not_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_MAX_ATTEMPTS", "1")
    store = S3ArtifactStore(make_s3_client("us-east-1", "http://127.0.0.1:9"), BUCKET)
    with pytest.raises(ArtifactStoreUnavailable, match="EndpointConnectionError"):
        store.check()


def test_the_kind_of_a_file_is_kept(s3: "S3Client", tmp_path: Path) -> None:
    store = S3ArtifactStore(s3, BUCKET)
    (tmp_path / "film.mp4").touch()
    store.put("bytes", b"", "video/mp4")
    store.put_file("file", tmp_path / "film.mp4", "video/mp4")
    for key in ("bytes", "file"):
        assert s3.head_object(Bucket=BUCKET, Key=key)["ContentType"] == "video/mp4"
