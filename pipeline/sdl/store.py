"""数据文件读写。

- data/datasets.toml：人工维护的数据集名单（程序只往后追加，不改已有内容）
- data/candidates.jsonl：从库源码抽出的候选
- data/checks/<YYYY-MM>.jsonl：每次检测每个地址一行
- data/baseline.jsonl：没有预期大小的文件第一次能下时读到的大小
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Iterable
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from sdl.models import Alternative, Candidate, Check, Dataset, FileEntry

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def write_jsonl(path: Path, records: Iterable[Any]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(_line(r))
            n += 1
    return n


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _line(r: Any) -> str:
    obj = asdict(r) if is_dataclass(r) else r
    return json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n"


# ---------- 数据集名单（TOML） ----------


def load_datasets(path: Path = DATA_DIR / "datasets.toml") -> list[Dataset]:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    return [
        Dataset(
            id=d["id"],
            name=d["name"],
            libraries=tuple(d["libraries"]),
            homepage=d.get("homepage", ""),
            files=tuple(FileEntry(x["url"], x.get("size")) for x in d.get("file", [])),
            alternatives=tuple(
                Alternative(x["platform"], x["url"], x.get("note", ""))
                for x in d.get("alternative", [])
            ),
            skip=d.get("skip", ""),
        )
        for d in raw.get("dataset", [])
    ]


def _q(s: str) -> str:
    """TOML 基本字符串。"""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dataset_to_toml(ds: Dataset) -> str:
    libs = ", ".join(_q(x) for x in ds.libraries)
    lines = [
        "[[dataset]]",
        f"id = {_q(ds.id)}",
        f"name = {_q(ds.name)}",
        f"libraries = [{libs}]",
        f"homepage = {_q(ds.homepage)}",
        f"skip = {_q(ds.skip)}",
    ]
    for f in ds.files:
        lines += ["", "[[dataset.file]]", f"url = {_q(f.url)}"]
        if f.size is not None:
            lines.append(f"size = {f.size}")
    for a in ds.alternatives:
        lines += [
            "",
            "[[dataset.alternative]]",
            f"platform = {_q(a.platform)}",
            f"url = {_q(a.url)}",
        ]
        if a.note:
            lines.append(f"note = {_q(a.note)}")
    return "\n".join(lines) + "\n"


def append_datasets(datasets: list[Dataset], path: Path) -> None:
    """只往文件末尾追加，不重写已有内容（人工写的注释和修改都保留）。"""
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for ds in datasets:
            f.write("\n" + dataset_to_toml(ds))


# ---------- 候选 ----------


def save_candidates(cands: list[Candidate], data_dir: Path = DATA_DIR) -> None:
    write_jsonl(data_dir / "candidates.jsonl", cands)


def load_candidates(data_dir: Path = DATA_DIR) -> list[Candidate]:
    return [
        Candidate(
            id=r["id"],
            name=r["name"],
            libraries=tuple(r["libraries"]),
            files=tuple(FileEntry(f["url"], f["size"]) for f in r["files"]),
            source=r["source"],
        )
        for r in read_jsonl(data_dir / "candidates.jsonl")
    ]


# ---------- 检测记录 ----------


def append_checks(checks: list[Check], data_dir: Path = DATA_DIR) -> None:
    by_month: dict[str, list[Check]] = {}
    for c in checks:
        by_month.setdefault(c.date[:7], []).append(c)
    for month, rows in by_month.items():
        path = data_dir / "checks" / f"{month}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as f:
            f.writelines(_line(r) for r in rows)


def load_checks(months: list[str], data_dir: Path = DATA_DIR) -> list[Check]:
    out: list[Check] = []
    for m in months:
        path = data_dir / "checks" / f"{m}.jsonl"
        if path.exists():
            out += [Check(**r) for r in read_jsonl(path)]
    return out


def recent_months(today: str, n: int) -> list[str]:
    """包括 today 所在月份在内的最近 n 个月，从早到晚。"""
    y, m = int(today[:4]), int(today[5:7])
    months = []
    for _ in range(n):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return months[::-1]


# ---------- 基准大小 ----------


def load_baseline(data_dir: Path = DATA_DIR) -> dict[str, int]:
    path = data_dir / "baseline.jsonl"
    if not path.exists():
        return {}
    return {r["url"]: r["size"] for r in read_jsonl(path)}


def save_baseline(baseline: dict[str, int], data_dir: Path = DATA_DIR) -> None:
    write_jsonl(
        data_dir / "baseline.jsonl", ({"url": u, "size": baseline[u]} for u in sorted(baseline))
    )
