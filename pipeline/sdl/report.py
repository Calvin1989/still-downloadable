"""把判定结果写成 Markdown 汇总（GitHub Actions 的 Summary 和终端里看）。纯函数。"""

from __future__ import annotations

from sdl.models import Check, Dataset, DatasetState

_LIBRARIES = (("torchvision", "torchvision"), ("tfds", "TFDS"))  # (内部名, 显示名)
_LABELS = {
    "dead": "失效",
    "partial": "部分文件失效",
    "long_unavailable": "长期无法下载",
    "failing": "观察中",
    "changed": "文件和记录不一致",
    "unknown": "没有数据",
}
_ORDER = list(_LABELS)  # 表格按这个顺序排，严重的在前


def summarize(
    datasets: list[Dataset],
    states: list[DatasetState],
    last_checks: dict[str, Check],
    today: str,
) -> str:
    by_id = {s.id: s for s in states}
    lines = [_headline(datasets, by_id, lib, label) for lib, label in _LIBRARIES]
    lines = [x for x in lines if x]
    rows = [(d, by_id[d.id]) for d in datasets if by_id[d.id].state in _LABELS]
    rows.sort(key=lambda r: (_ORDER.index(r[1].state), r[0].name))
    lines.append("")
    if not rows:
        lines.append("全部能下载。")
    else:
        lines += [
            "| 数据集 | 状态 | 从这天起 | 最后一次能下载 | 最近一次检测 |",
            "|---|---|---|---|---|",
        ]
        lines += [_row(d, s, last_checks) for d, s in rows]
    lines += ["", f"（{today}，最近 90 天）"]
    return "\n".join(lines) + "\n"


def _headline(datasets, by_id, lib: str, label: str) -> str:
    mine = [d for d in datasets if lib in d.libraries]
    if not mine:
        return ""
    checked = [by_id[d.id].state for d in mine if by_id[d.id].state != "skipped"]
    n = {k: checked.count(k) for k in ("dead", "partial", "long_unavailable")}
    text = (
        f"{label}：{len(checked)} 个数据集里，{n['dead']} 个失效，"
        f"{n['partial']} 个部分文件失效，{n['long_unavailable']} 个长期无法下载。"
    )
    skipped = len(mine) - len(checked)
    if skipped:
        text += f"另有 {skipped} 个未检测（需要登录等原因）。"
    return text


def _row(d: Dataset, s: DatasetState, last_checks: dict[str, Check]) -> str:
    bad = [f for f in s.files if f.state != "up"] or list(s.files)
    since = min((f.since for f in bad if f.since), default="")
    last_up = max((f.last_up for f in bad if f.last_up), default="")
    check = next((last_checks[f.url] for f in bad if f.url in last_checks), None)
    return f"| {d.name} | {_LABELS[s.state]} | {since} | {last_up} | {_describe(check)} |"


def _describe(c: Check | None) -> str:
    if c is None:
        return ""
    if c.error:
        return c.error
    text = f"HTTP {c.http_status}"
    if c.detected == "html" and c.http_status in (200, 206):
        text += "（网页）"
    return text
