from datetime import date, timedelta

import pytest
from conftest import make_check

from sdl.build import build_site, day_color, uptime
from sdl.models import Dataset, Day, FileEntry

U, C, F, T, N = Day.UP, Day.UP_CHANGED, Day.FAILED, Day.UNAVAILABLE, Day.NO_DATA


@pytest.mark.parametrize(
    "days,color",
    [
        ([N, N], "none"),
        ([F, F], "down"),
        ([F, N], "down"),
        ([F, U], "partial"),
        ([F, T], "partial"),
        ([U, U], "up"),
        ([U, N], "up"),
        ([U, C], "warn"),
        ([T, U], "warn"),
    ],
)
def test_day_color(days, color):
    assert day_color(days) == color


def test_uptime():
    assert uptime(["up", "up", "down", "none"]) == 67
    assert uptime(["none", "none"]) is None


def ds_list(extra_skip=False):
    out = [
        Dataset("a", "A", ("tfds",), "", (FileEntry("https://x/a.tgz"),)),
        Dataset("b", "B", ("torchvision",), "", (FileEntry("https://x/b.tgz"),)),
    ]
    if extra_skip:
        out.append(Dataset("s", "S", ("tfds",), "", (), skip="需登录"))
    return out


def checks_for(statuses):
    """{数据集 id: [每天的状态码]}，从 2026-12-06 起每天一次。206 表示能下的 gzip。"""
    out = []
    for id_, codes in statuses.items():
        for i, code in enumerate(codes):
            day = (date(2026, 12, 6) + timedelta(days=i)).isoformat()
            out.append(
                make_check(
                    date=day,
                    time="03:30",
                    url=f"https://x/{id_}.tgz",
                    http_status=code,
                    detected="gzip" if code == 206 else "unknown",
                )
            )
    return out


def by_id(site, id_):
    return next(d for d in site["datasets"] if d["id"] == id_)


def test_build_site_counts_bars_and_since_at_start(cfg):
    site = build_site(
        ds_list(),
        checks_for({"a": [404] * 4, "b": [206, 404, 404, 404]}),
        {},
        cfg,
        "2026-12-09",
        days=5,
    )
    a, b = by_id(site, "a"), by_id(site, "b")
    assert (a["state"], a["since"], a["since_at_start"]) == ("dead", "2026-12-06", True)
    assert (b["state"], b["since"], b["since_at_start"], b["last_up"]) == (
        "dead",
        "2026-12-07",
        False,
        "2026-12-06",
    )
    assert [c for _, c in a["bars"]] == ["none", "down", "down", "down", "down"]
    assert a["bars"][0][0] == "2026-12-05"
    assert site["first_day"] == "2026-12-06" and site["generated"] == "2026-12-09 03:30"
    assert site["counts"]["dead"] == 2 and site["counts"]["checked"] == 2
    assert a["files"][0]["last"] == {"status": 404}
    assert b["uptime"] == 25


def test_events_start_then_new_failure(cfg):
    site = build_site(
        ds_list(),
        checks_for({"a": [404] * 4, "b": [206, 404, 404, 404]}),
        {},
        cfg,
        "2026-12-09",
        days=5,
    )
    assert [(e["date"], e["kind"], e["id"]) for e in site["events"]] == [
        ("2026-12-07", "dead", "b"),  # b 的事件日期是第一个失败日
        ("2026-12-06", "start", ""),
    ]
    assert site["events"][1]["count"] == 1
    assert site["events"][0]["name"] == "B"


def test_recovered_event(cfg):
    site = build_site(
        ds_list(),
        checks_for({"a": [404, 404, 404, 206], "b": [206] * 4}),
        {},
        cfg,
        "2026-12-09",
        days=5,
    )
    kinds = [(e["date"], e["kind"], e["id"]) for e in site["events"]]
    assert ("2026-12-09", "recovered", "a") in kinds
    assert ("2026-12-06", "start", "") in kinds


def test_empty_checks(cfg):
    site = build_site(ds_list(), [], {}, cfg, "2026-12-09", days=3)
    assert site["generated"] == "" and site["first_day"] == "" and site["events"] == []
    assert all(d["state"] == "unknown" for d in site["datasets"])
    assert all(f["last"] is None for d in site["datasets"] for f in d["files"])


def test_order_and_skipped(cfg):
    site = build_site(
        ds_list(extra_skip=True),
        checks_for({"a": [404] * 4, "b": [206] * 4}),
        {},
        cfg,
        "2026-12-09",
    )
    assert [d["state"] for d in site["datasets"]] == ["dead", "up", "skipped"]
    assert len(site["datasets"][0]["bars"]) == 90
    assert site["counts"]["skipped"] == 1 and site["counts"]["checked"] == 2


def test_last_check_codes(cfg):
    checks = [
        make_check(date="2026-12-06", url="https://x/a.tgz", http_status=200, detected="html"),
        make_check(
            date="2026-12-06",
            url="https://x/b.tgz",
            http_status=None,
            error="dns",
            detected="unknown",
        ),
    ]
    site = build_site(ds_list(), checks, {}, cfg, "2026-12-06", days=1)
    assert by_id(site, "a")["files"][0]["last"] == {"status": 200, "html": True}
    assert by_id(site, "b")["files"][0]["last"] == {"error": "dns"}
