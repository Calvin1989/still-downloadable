import dataclasses

import pytest

from sdl.config import load_config
from sdl.models import Check

_CHECK_DEFAULTS = dict(
    date="2026-12-07",
    time="02:17",
    url="https://a/x.tgz",
    http_status=206,
    final_host="a",
    content_type="application/gzip",
    total_bytes=None,
    detected="gzip",
    head_hex="",
    page_marker="",
    error="",
)


def make_check(**kw) -> Check:
    return Check(**{**_CHECK_DEFAULTS, **kw})


@pytest.fixture
def cfg():
    return dataclasses.replace(load_config(), timeout_seconds=5)
