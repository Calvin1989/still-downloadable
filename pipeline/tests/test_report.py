from conftest import make_check

from sdl.models import Dataset, DatasetState, FileEntry, FileState
from sdl.report import summarize


def ds(id_, libs, skip=""):
    return Dataset(id_, id_, libs, "", (FileEntry(f"https://x/{id_}"),), skip=skip)


def state(id_, st, since=None, last_up=None):
    return DatasetState(id_, st, (FileState(f"https://x/{id_}", st, since, last_up, ()),))


def last(id_, status):
    return make_check(url=f"https://x/{id_}", http_status=status)


def test_summary_headline_and_table():
    md = summarize(
        [ds("a", ("torchvision",)), ds("b", ("torchvision",)), ds("c", ("tfds",))],
        [
            state("a", "dead", since="2026-12-02", last_up="2026-12-01"),
            state("b", "up"),
            state("c", "up"),
        ],
        {"https://x/a": last("a", 404)},
        "2026-12-07",
    )
    assert md.startswith(
        "torchvision：2 个数据集里，1 个失效，0 个部分文件失效，0 个长期无法下载。"
    )
    assert "TFDS：1 个数据集里，0 个失效" in md
    assert "| a | 失效 | 2026-12-02 | 2026-12-01 | HTTP 404 |" in md
    assert "| b |" not in md


def test_summary_all_fine():
    assert "全部能下载" in summarize([ds("a", ("tfds",))], [state("a", "up")], {}, "2026-12-07")


def test_summary_counts_dataset_in_both_libraries_and_notes_skipped():
    md = summarize(
        [ds("a", ("tfds", "torchvision")), ds("b", ("torchvision",), skip="需登录")],
        [state("a", "up"), DatasetState("b", "skipped", ())],
        {},
        "2026-12-07",
    )
    assert "torchvision：1 个数据集里，0 个失效" in md
    assert "另有 1 个未检测" in md
    assert "TFDS：1 个数据集里" in md


def test_summary_shows_network_error_and_failing_label():
    md = summarize(
        [ds("a", ("tfds",))],
        [state("a", "failing", since="2026-12-06", last_up="2026-12-05")],
        {"https://x/a": make_check(url="https://x/a", http_status=None, error="timeout")},
        "2026-12-07",
    )
    assert "| a | 观察中 | 2026-12-06 | 2026-12-05 | timeout |" in md
