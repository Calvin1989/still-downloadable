"""把检测记录和名单汇总成网站用的一份数据（可以直接 json.dump）。纯函数。

网页上的句子不在这里，这里只放数字、日期和状态代码；文案在 web/i18n.json。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sdl import classify
from sdl.config import Config
from sdl.models import Check, Dataset, Day

GROUP_ORDER = (
    "dead",
    "partial",
    "long_unavailable",
    "failing",
    "changed",
    "unknown",
    "up",
    "skipped",
)
_BAD = {"dead", "partial", "long_unavailable"}
_EVENT_DAYS = 30  # 事件记录最多列多少天


def day_color(days: list[Day]) -> str:
    """一个数据集某一天的颜色，由各文件当天的状态合成（只看有数据的文件）。"""
    seen = [d for d in days if d != Day.NO_DATA]
    if not seen:
        return "none"
    failed = sum(d == Day.FAILED for d in seen)
    if failed == len(seen):
        return "down"
    if failed:
        return "partial"
    if all(d == Day.UP for d in seen):
        return "up"
    return "warn"


def uptime(colors: list[str]) -> int | None:
    seen = [c for c in colors if c != "none"]
    if not seen:
        return None
    return round(100 * sum(c == "up" for c in seen) / len(seen))


def build_site(
    datasets: list[Dataset],
    checks: list[Check],
    baseline: dict[str, int],
    cfg: Config,
    today: str,
    days: int = 90,
) -> dict[str, Any]:
    start = (date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()
    expected = {
        f.url: f.size if f.size is not None else baseline.get(f.url)
        for d in datasets
        if not d.skip
        for f in d.files
    }
    by_url = classify.daily(checks, expected, cfg, start, today)
    dated = sorted(checks, key=lambda c: (c.date, c.time))
    first_day = dated[0].date if dated else ""
    last = {c.url: c for c in dated}

    rows = [_row(d, by_url, last, first_day, cfg) for d in datasets]
    rows.sort(key=lambda r: (GROUP_ORDER.index(r["state"]), r["name"].lower()))
    counts = {s: sum(r["state"] == s for r in rows) for s in GROUP_ORDER}
    counts["checked"] = len(rows) - counts["skipped"]
    return {
        "generated": f"{dated[-1].date} {dated[-1].time}" if dated else "",
        "first_day": first_day,
        "counts": counts,
        "datasets": rows,
        "events": _events(datasets, by_url, first_day, today, cfg) if first_day else [],
    }


def _row(d: Dataset, by_url, last: dict[str, Check], first_day: str, cfg: Config) -> dict:
    alternatives = [{"platform": a.platform, "url": a.url, "note": a.note} for a in d.alternatives]
    base = {
        "id": d.id,
        "name": d.name,
        "libraries": list(d.libraries),
        "homepage": d.homepage,
        "skip": d.skip,
        "alternatives": alternatives,
    }
    if d.skip:
        return {
            **base,
            "state": "skipped",
            "since": None,
            "since_at_start": False,
            "last_up": None,
            "uptime": None,
            "bars": [],
            "files": [],
        }
    fstates = [classify.file_state(f.url, by_url[f.url], cfg) for f in d.files]
    state = classify.dataset_state(d, fstates).state
    bad = [f for f in fstates if f.state != "up"] or fstates
    since = min((f.since for f in bad if f.since), default=None)
    last_up = max((f.last_up for f in bad if f.last_up), default=None)
    dates = [day for day, _ in by_url[d.files[0].url]] if d.files else []
    bars = [[day, day_color([by_url[f.url][i][1] for f in d.files])] for i, day in enumerate(dates)]
    files = [
        {
            "url": f.url,
            "state": f.state,
            "since": f.since,
            "last_up": f.last_up,
            "last": _last_code(last.get(f.url)),
        }
        for f in fstates
    ]
    return {
        **base,
        "state": state,
        "since": since,
        "since_at_start": bool(since) and since == first_day,
        "last_up": last_up,
        "uptime": uptime([c for _, c in bars]),
        "bars": bars,
        "files": files,
    }


def _last_code(c: Check | None) -> dict | None:
    if c is None:
        return None
    if c.error:
        return {"error": c.error}
    code: dict[str, Any] = {"status": c.http_status}
    if c.detected == "html" and c.http_status in (200, 206):
        code["html"] = True
    return code


def _events(datasets, by_url, first_day: str, today: str, cfg: Config) -> list[dict]:
    """按天重放判定，记下进入、改变、离开"有问题"状态的事件。"""
    checked = [d for d in datasets if not d.skip and d.files]
    dates = [day for day, _ in by_url[checked[0].files[0].url]] if checked else []
    lo = dates.index(first_day) if first_day in dates else 0
    events, at_start = [], set()
    for d in checked:
        prev = None
        for i in range(lo, len(dates)):
            fs = [classify.file_state(f.url, by_url[f.url][: i + 1], cfg) for f in d.files]
            state = classify.dataset_state(d, fs).state
            if state in _BAD and state != prev:
                bad = [f for f in fs if f.state != "up"]
                since = min((f.since for f in bad if f.since), default=dates[i])
                if since == first_day:
                    at_start.add(d.id)
                else:
                    events.append(
                        {"date": since, "kind": state, "id": d.id, "name": d.name, "count": 0}
                    )
            elif prev in _BAD and state not in _BAD:
                events.append(
                    {"date": dates[i], "kind": "recovered", "id": d.id, "name": d.name, "count": 0}
                )
            prev = state
    events.append(
        {"date": first_day, "kind": "start", "id": "", "name": "", "count": len(at_start)}
    )
    cutoff = (date.fromisoformat(today) - timedelta(days=_EVENT_DAYS - 1)).isoformat()
    events = [e for e in events if e["date"] >= cutoff or e["kind"] == "start"]
    events.sort(key=lambda e: (e["date"], e["kind"] != "start"), reverse=True)
    return events
