"""Rows from before a field was there are read all the same."""

from studio.domain import RenderJob, VideoModelConfig, plan_render
from tests.builders import NOW, RUN_ID, make_video_model


def test_old_rows_default_new_flags_false() -> None:
    model = make_video_model().model_dump(mode="json", exclude={"keeps_idempotency_key"})
    assert VideoModelConfig.model_validate(model).keeps_idempotency_key is False

    job = plan_render(RUN_ID, 1, "s01", make_video_model(), NOW)
    old = job.model_dump(mode="json", exclude={"order_open": True, "video_model": {"keeps_idempotency_key"}})
    read = RenderJob.model_validate(old)
    assert (read.order_open, read.video_model.keeps_idempotency_key) == (False, False)
    assert read.idempotency_key == job.idempotency_key
