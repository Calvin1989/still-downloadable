import dataclasses

import pytest
from conftest import make_check

from sdl.classify import (
    classify_check,
    daily,
    dataset_state,
    day_status,
    file_state,
    new_baseline,
)
from sdl.models import Dataset, DatasetState, Day, FileEntry, FileState, Result


@pytest.fixture
def cfg_blocked(cfg):
    return dataclasses.replace(cfg, blocked_hosts=("blocked.example",))


@pytest.mark.parametrize(
    "kw,size,result",
    [
        (
            dict(http_status=206, detected="gzip", total_bytes=10, url="https://a/x.tgz"),
            10,
            Result.OK,
        ),
        (
            dict(http_status=206, detected="gzip", total_bytes=11, url="https://a/x.tgz"),
            10,
            Result.CHANGED,
        ),
        (
            dict(http_status=200, detected="gzip", total_bytes=None, url="https://a/x.tgz"),
            10,
            Result.OK,
        ),
        (dict(http_status=200, detected="html", url="https://a/x.zip"), None, Result.NOT_FILE),
        (dict(http_status=200, detected="html", url="https://a/data"), None, Result.NOT_FILE),
        (dict(http_status=200, detected="gzip", url="https://a/x.zip"), None, Result.NOT_FILE),
        (dict(http_status=404), None, Result.GONE),
        (dict(http_status=410), None, Result.GONE),
        (dict(http_status=403, final_host="s3.amazonaws.com"), None, Result.GONE),
        (dict(http_status=403, final_host="blocked.example"), None, Result.BLOCKED),
        (
            dict(http_status=403, final_host="", url="https://blocked.example/x.zip"),
            None,
            Result.BLOCKED,
        ),
        (dict(http_status=429), None, Result.TEMPORARY),
        (dict(http_status=503), None, Result.TEMPORARY),
        (dict(http_status=None, error="timeout"), None, Result.TEMPORARY),
        (dict(http_status=None, error="other:ConnectionRefusedError"), None, Result.TEMPORARY),
        (dict(http_status=None, error="dns"), None, Result.GONE),
        (
            dict(http_status=200, detected="html", page_marker="gdrive_quota"),
            None,
            Result.TEMPORARY,
        ),
        (
            dict(http_status=200, detected="html", page_marker="gdrive_confirm"),
            None,
            Result.GDRIVE_CONFIRM,
        ),
        (dict(http_status=401), None, Result.GONE),
        (
            dict(http_status=206, detected="unknown", url="https://a/VOCtrainval.tar"),
            None,
            Result.OK,
        ),
    ],
)
def test_classify_check(kw, size, result, cfg_blocked):
    assert classify_check(make_check(**kw), size, cfg_blocked) == result


def test_day_status():
    assert day_status([Result.GONE, Result.OK]) == Day.UP
    assert day_status([Result.GDRIVE_CONFIRM]) == Day.UP
    assert day_status([Result.CHANGED, Result.GONE]) == Day.UP_CHANGED
    assert day_status([Result.GONE, Result.NOT_FILE]) == Day.FAILED
    assert day_status([Result.GONE, Result.TEMPORARY]) == Day.UNAVAILABLE
    assert day_status([Result.BLOCKED]) == Day.UNAVAILABLE
    assert day_status([]) == Day.NO_DATA


U, C, F, T, N = Day.UP, Day.UP_CHANGED, Day.FAILED, Day.UNAVAILABLE, Day.NO_DATA


def days(*ds):
    return [(f"2026-12-{i + 1:02d}", d) for i, d in enumerate(ds)]


def test_dead_after_three_failed_days(cfg):
    s = file_state("u", days(U, F, F, F), cfg)
    assert (s.state, s.since, s.last_up) == ("dead", "2026-12-02", "2026-12-01")


def test_dead_without_any_up_day(cfg):
    s = file_state("u", days(F, F, F), cfg)
    assert (s.state, s.since, s.last_up) == ("dead", "2026-12-01", None)


def test_two_failed_days_is_failing(cfg):
    assert file_state("u", days(U, F, F), cfg).state == "failing"


def test_no_data_and_unavailable_neither_break_nor_count(cfg):
    assert file_state("u", days(U, F, N, T, F, F), cfg).state == "dead"
    assert file_state("u", days(U, F, N, T, F), cfg).state == "failing"


def test_one_up_day_recovers(cfg):
    s = file_state("u", days(F, F, F, U), cfg)
    assert (s.state, s.since, s.last_up) == ("up", None, "2026-12-04")


def test_long_unavailable_after_14_days(cfg):
    s = file_state("u", days(U, *[T] * 14), cfg)
    assert (s.state, s.since) == ("long_unavailable", "2026-12-02")
    assert file_state("u", days(U, *[T] * 13), cfg).state == "failing"


def test_changed_and_unknown(cfg):
    assert file_state("u", days(U, C), cfg).state == "changed"
    assert file_state("u", days(N, N), cfg).state == "unknown"
    assert file_state("u", days(U, C, U), cfg).state == "up"


def test_file_state_keeps_days(cfg):
    d = days(U, N, F)
    assert file_state("u", d, cfg).days == tuple(d)


def test_daily_fills_missing_days_and_crosses_month(cfg):
    checks = [
        make_check(date="2026-11-30", url="u", http_status=404),
        make_check(date="2026-12-02", url="u", http_status=404),
    ]
    d = daily(checks, {"u": None}, cfg, "2026-11-30", "2026-12-02")["u"]
    assert d == [("2026-11-30", F), ("2026-12-01", N), ("2026-12-02", F)]


def test_daily_two_runs_one_ok_is_up(cfg):
    checks = [
        make_check(date="2026-12-01", time="02:17", url="u", http_status=404),
        make_check(date="2026-12-01", time="14:17", url="u", http_status=206),
    ]
    assert daily(checks, {"u": None}, cfg, "2026-12-01", "2026-12-01")["u"] == [("2026-12-01", U)]


def test_daily_url_never_checked_is_all_no_data(cfg):
    assert daily([], {"u": None}, cfg, "2026-12-01", "2026-12-02")["u"] == [
        ("2026-12-01", N),
        ("2026-12-02", N),
    ]


def test_daily_uses_expected_size(cfg):
    checks = [make_check(date="2026-12-01", url="u.tgz", http_status=206, total_bytes=9)]
    assert daily(checks, {"u.tgz": 8}, cfg, "2026-12-01", "2026-12-01")["u.tgz"] == [
        ("2026-12-01", C)
    ]


def fs(state):
    return FileState("u", state, None, None, ())


def ds(**kw):
    return Dataset(
        **{"id": "a", "name": "A", "libraries": ("tfds",), "homepage": "", "files": (), **kw}
    )


def test_dataset_state():
    up, dead = fs("up"), fs("dead")
    assert dataset_state(ds(), [up, dead]).state == "partial"
    assert dataset_state(ds(), [dead, dead]).state == "dead"
    assert dataset_state(ds(skip="需登录"), []).state == "skipped"
    assert dataset_state(ds(), [up, fs("changed")]).state == "changed"
    assert dataset_state(ds(), [up, fs("long_unavailable")]).state == "long_unavailable"
    assert dataset_state(ds(), [up, fs("failing")]).state == "failing"
    assert dataset_state(ds(), [up, up]).state == "up"
    assert dataset_state(ds(), [up, fs("unknown")]).state == "unknown"
    assert dataset_state(ds(), [up]) == DatasetState("a", "up", (up,))


def test_new_baseline_takes_first_ok_size_only_for_unsized(cfg):
    d = [Dataset("a", "A", ("torchvision",), "", (FileEntry("u1"), FileEntry("u2", 5)))]
    checks = [
        make_check(url="u1", http_status=404),
        make_check(url="u1", http_status=206, total_bytes=7, detected="unknown"),
        make_check(url="u1", http_status=206, total_bytes=8, detected="unknown"),
        make_check(url="u2", http_status=206, total_bytes=9, detected="unknown"),
    ]
    assert new_baseline(checks, {}, d, cfg) == {"u1": 7}
    assert new_baseline(checks, {"u1": 3}, d, cfg) == {"u1": 3}
