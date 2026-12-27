from studio.film.captions import make_captions


def test_each_scene_has_one_caption_for_as_long_as_it_lasts() -> None:
    captions = make_captions([("Sam sets off.", 4.5), ("He\n\narrives  <late> & wet --> home.", 3600)])
    assert captions == (
        "WEBVTT\n"
        "\n00:00:00.000 --> 00:00:04.500\nSam sets off.\n"
        "\n00:00:04.500 --> 01:00:04.500\nHe arrives &lt;late&gt; &amp; wet --&gt; home.\n"
    )
