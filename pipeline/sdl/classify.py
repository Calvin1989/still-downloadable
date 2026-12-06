"""判定（DESIGN.md 4.2、4.3）。纯函数，不发网络请求。

一次检测 → Result；一天的几次检测 → Day；一串日子 → FileState；多个文件 → DatasetState。
"""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlsplit

from sdl.config import Config
from sdl.formats import compatible, expected_kind
from sdl.models import Check, Dataset, DatasetState, Day, FileState, Result

_UP_DAYS = (Day.UP, Day.UP_CHANGED)


def classify_check(check: Check, expected_size: int | None, cfg: Config) -> Result:
    if check.error == "dns":
        return Result.GONE
    if check.error:
        return Result.TEMPORARY
    if check.page_marker == "gdrive_quota":
        return Result.TEMPORARY
    if check.page_marker == "gdrive_confirm":
        return Result.GDRIVE_CONFIRM
    status = check.http_status
    if status is None:  # 没有错误也没有状态码，不应出现；按暂时问题处理
        return Result.TEMPORARY
    if status == 429 or status >= 500:
        return Result.TEMPORARY
    if status in (404, 410):
        return Result.GONE
    if status == 403:
        hosts = {check.final_host.lower(), (urlsplit(check.url).hostname or "").lower()}
        return Result.BLOCKED if hosts & set(cfg.blocked_hosts) else Result.GONE
    if status in (200, 206):
        if not compatible(expected_kind(check.url), check.detected):
            return Result.NOT_FILE
        sizes = (expected_size, check.total_bytes)
        if None not in sizes and sizes[0] != sizes[1]:
            return Result.CHANGED
        return Result.OK
    return Result.GONE


def day_status(results: list[Result]) -> Day:
    if not results:
        return Day.NO_DATA
    if Result.OK in results or Result.GDRIVE_CONFIRM in results:
        return Day.UP
    if Result.CHANGED in results:
        return Day.UP_CHANGED
    if all(r in (Result.GONE, Result.NOT_FILE) for r in results):
        return Day.FAILED
    return Day.UNAVAILABLE


def daily(
    checks: list[Check], expected: dict[str, int | None], cfg: Config, start: str, end: str
) -> dict[str, list[tuple[str, Day]]]:
    """expected 里的每个地址，从 start 到 end（含）每天一项。没检测的日子是 NO_DATA。"""
    results: dict[tuple[str, str], list[Result]] = {}
    for c in checks:
        if c.url in expected and start <= c.date <= end:
            results.setdefault((c.url, c.date), []).append(classify_check(c, expected[c.url], cfg))
    dates = _date_range(start, end)
    return {u: [(d, day_status(results.get((u, d), []))) for d in dates] for u in expected}


def _date_range(start: str, end: str) -> list[str]:
    d, last = date.fromisoformat(start), date.fromisoformat(end)
    out = []
    while d <= last:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def file_state(url: str, days: list[tuple[str, Day]], cfg: Config) -> FileState:
    """尾段算法（DESIGN.md 4.3）：最后一个能下的日子之后、跳过没有数据的日子。"""
    real = [(d, s) for d, s in days if s != Day.NO_DATA]
    kept = tuple(days)
    if not real:
        return FileState(url, "unknown", None, None, kept)
    last_up_i = max((i for i, (_, s) in enumerate(real) if s in _UP_DAYS), default=-1)
    last_up = real[last_up_i][0] if last_up_i >= 0 else None
    tail = real[last_up_i + 1 :]
    failed = [d for d, s in tail if s == Day.FAILED]
    if len(failed) >= cfg.dead_days:
        return FileState(url, "dead", failed[0], last_up, kept)
    if len(tail) >= cfg.long_unavailable_days:
        return FileState(url, "long_unavailable", tail[0][0], last_up, kept)
    if tail:
        return FileState(url, "failing", tail[0][0], last_up, kept)
    state = "changed" if real[-1][1] == Day.UP_CHANGED else "up"
    return FileState(url, state, None, last_up, kept)


def dataset_state(ds: Dataset, files: list[FileState]) -> DatasetState:
    states = [f.state for f in files]
    if ds.skip:
        state = "skipped"
    elif states and all(s == "dead" for s in states):
        state = "dead"
    elif "dead" in states:
        state = "partial"
    elif "long_unavailable" in states:
        state = "long_unavailable"
    elif "failing" in states:
        state = "failing"
    elif "changed" in states:
        state = "changed"
    elif states and all(s == "up" for s in states):
        state = "up"
    else:
        state = "unknown"
    return DatasetState(ds.id, state, tuple(files))


def new_baseline(
    checks: list[Check], known: dict[str, int], datasets: list[Dataset], cfg: Config
) -> dict[str, int]:
    """没有预期大小的文件，记下第一次能下时读到的大小。返回合并后的完整字典。"""
    unsized = {f.url for d in datasets for f in d.files if f.size is None}
    out = dict(known)
    for c in checks:
        fresh = c.url in unsized and c.url not in out and c.total_bytes is not None
        if fresh and classify_check(c, None, cfg) == Result.OK:
            out[c.url] = c.total_bytes
    return out
