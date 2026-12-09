from conftest import make_check

from sdl.models import Alternative, Dataset, FileEntry
from sdl.store import (
    append_checks,
    append_datasets,
    load_baseline,
    load_checks,
    load_datasets,
    recent_months,
    save_baseline,
)


def test_dataset_toml_round_trip(tmp_path):
    ds = Dataset(
        "cifar10",
        "CIFAR-10",
        ("torchvision", "tfds"),
        "https://h/",
        (FileEntry("https://a/x.tar.gz", 170498071), FileEntry("https://a/y.zip")),
        (Alternative("Hugging Face", "https://hf/x"),),
        "",
    )
    p = tmp_path / "datasets.toml"
    p.write_text("# 人工维护\n", encoding="utf-8")
    append_datasets([ds], p)
    assert load_datasets(p) == [ds]
    assert p.read_text(encoding="utf-8").startswith("# 人工维护\n")


def test_toml_escapes_quotes_and_backslashes(tmp_path):
    ds = Dataset("x", 'A "B" \\ C', ("tfds",), "", (FileEntry("https://a/?id=1&b=2"),))
    p = tmp_path / "d.toml"
    p.write_text("", encoding="utf-8")
    append_datasets([ds], p)
    assert load_datasets(p)[0].name == 'A "B" \\ C'


def test_append_twice_keeps_both(tmp_path):
    p = tmp_path / "d.toml"
    p.write_text("", encoding="utf-8")
    a = Dataset("a", "A", ("tfds",), "", (FileEntry("https://a/1"),))
    b = Dataset("b", "B", ("tfds",), "", (FileEntry("https://b/1"),), skip="需登录")
    append_datasets([a], p)
    append_datasets([b], p)
    assert load_datasets(p) == [a, b]


def test_checks_go_to_month_files_and_load_across_months(tmp_path):
    a = make_check(date="2026-11-30", url="u")
    b = make_check(date="2026-12-01", url="u")
    append_checks([a, b], tmp_path)
    assert (tmp_path / "checks" / "2026-11.jsonl").exists()
    assert load_checks(["2026-11", "2026-12", "2027-01"], tmp_path) == [a, b]


def test_append_checks_appends_not_overwrites(tmp_path):
    a = make_check(time="02:17")
    b = make_check(time="14:17")
    append_checks([a], tmp_path)
    append_checks([b], tmp_path)
    assert load_checks(["2026-12"], tmp_path) == [a, b]


def test_recent_months_crosses_year():
    assert recent_months("2027-01-15", 4) == ["2026-10", "2026-11", "2026-12", "2027-01"]


def test_baseline_round_trip(tmp_path):
    save_baseline({"https://b": 2, "https://a": 1}, tmp_path)
    assert load_baseline(tmp_path) == {"https://a": 1, "https://b": 2}
    assert load_baseline(tmp_path / "missing") == {}


def test_alternative_note_round_trip(tmp_path):
    ds = Dataset(
        "a",
        "A",
        ("tfds",),
        "",
        (FileEntry("https://a/1"),),
        (
            Alternative("Hugging Face", "https://hf/a", "官方新地址"),
            Alternative("Kaggle", "https://k/a"),
        ),
    )
    p = tmp_path / "d.toml"
    p.write_text("", encoding="utf-8")
    append_datasets([ds], p)
    assert load_datasets(p) == [ds]
    assert p.read_text(encoding="utf-8").count("note =") == 1  # 空的 note 不写
