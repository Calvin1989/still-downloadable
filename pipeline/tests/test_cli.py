import json

import pytest
from conftest import make_check
from local_server import serve

from sdl.cli import main
from sdl.models import Candidate, Dataset, FileEntry
from sdl.store import (
    append_checks,
    append_datasets,
    load_baseline,
    load_checks,
    load_datasets,
    save_candidates,
)


@pytest.fixture
def tmp_data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    save_candidates(
        [
            Candidate(
                "cifar10", "cifar", ("torchvision",), (FileEntry("https://a/c.tar.gz"),), "s"
            ),
            Candidate("mnist", "mnist", ("tfds",), (FileEntry("https://a/m.gz", 3),), "s"),
        ],
        d,
    )
    (d / "datasets.toml").write_text("# 人工维护\n", encoding="utf-8")
    append_datasets(
        [Dataset("cifar10", "CIFAR-10", ("torchvision",), "", (FileEntry("https://a/c.tar.gz"),))],
        d / "datasets.toml",
    )
    return d


def test_cli_add_skips_existing(tmp_data, capsys):
    assert main(["add", "cifar10", "mnist", "--data-dir", str(tmp_data)]) == 0
    got = load_datasets(tmp_data / "datasets.toml")
    assert [d.id for d in got] == ["cifar10", "mnist"]
    assert got[0].name == "CIFAR-10"  # 已有的不动
    assert "cifar10" in capsys.readouterr().out  # 提示跳过


def test_cli_add_unknown_id_fails(tmp_data):
    assert main(["add", "nope", "--data-dir", str(tmp_data)]) == 1


def test_cli_report_writes_step_summary(tmp_data, tmp_path, monkeypatch, capsys):
    out = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(out))
    append_checks(
        [make_check(date="2026-12-07", url="https://a/c.tar.gz", http_status=404)], tmp_data
    )
    assert main(["report", "--today", "2026-12-07", "--data-dir", str(tmp_data)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("torchvision：")
    assert "观察中" in text
    assert text.strip() in capsys.readouterr().out


def test_cli_probe_writes_checks_and_baseline(tmp_path, monkeypatch):
    for k in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.delenv(k, raising=False)
    base, _, close = serve()
    try:
        d = tmp_path / "data"
        d.mkdir()
        (d / "datasets.toml").write_text("", encoding="utf-8")
        append_datasets(
            [
                Dataset("r", "R", ("torchvision",), "", (FileEntry(base + "/range.tar.gz"),)),
                Dataset("m", "M", ("tfds",), "", (FileEntry(base + "/missing", 5),)),
                Dataset("s", "S", ("tfds",), "", (FileEntry(base + "/limited"),), skip="需登录"),
            ],
            d / "datasets.toml",
        )
        assert main(["probe", "--data-dir", str(d)]) == 0
        months = sorted(p.stem for p in (d / "checks").glob("*.jsonl"))
        checks = load_checks(months, d)
        assert sorted(c.url for c in checks) == [base + "/missing", base + "/range.tar.gz"]
        assert load_baseline(d) == {base + "/range.tar.gz": 1000000}
    finally:
        close()


def test_cli_without_command_shows_usage(capsys):
    assert main([]) == 2


def test_cli_build_writes_status_json(tmp_data):
    append_checks(
        [make_check(date="2026-12-07", url="https://a/c.tar.gz", http_status=404)], tmp_data
    )
    assert main(["build", "--today", "2026-12-07", "--data-dir", str(tmp_data)]) == 0
    site = json.loads((tmp_data / "site" / "status.json").read_text(encoding="utf-8"))
    assert site["datasets"][0]["id"] == "cifar10" and site["first_day"] == "2026-12-07"


def test_cli_render_after_build(tmp_data, tmp_path):
    append_checks(
        [make_check(date="2026-12-07", url="https://a/c.tar.gz", http_status=404)], tmp_data
    )
    assert main(["build", "--today", "2026-12-07", "--data-dir", str(tmp_data)]) == 0
    out = tmp_path / "public"
    assert main(["render", "--out", str(out), "--data-dir", str(tmp_data)]) == 0
    assert "CIFAR-10" in (out / "zh" / "index.html").read_text(encoding="utf-8")
