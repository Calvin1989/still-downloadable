"""命令行入口：python -m sdl <步骤>。

candidates --torchvision 目录 --tfds 目录   从库源码抽候选，写 data/candidates.jsonl
add ID [ID ...]                             把候选追加进 data/datasets.toml
probe                                       检测全部地址，追加检测记录
report [--today YYYY-MM-DD]                 打印最近 90 天的汇总
sample URL --out 文件                        存下地址返回的开头字节（做测试样例）
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sdl import build, classify, probe, render, report, seed, store
from sdl.config import load_config
from sdl.models import Check, Dataset

_REPORT_DAYS = 90
_REPORT_MONTHS = 4  # 90 天最多跨 4 个月份文件


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    return args.func(args)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m sdl")
    sub = p.add_subparsers(dest="command")

    def add(name: str, func, help_: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--data-dir", type=Path, default=store.DATA_DIR)
        sp.set_defaults(func=func)
        return sp

    sp = add("candidates", _candidates, "从库源码抽候选")
    sp.add_argument("--torchvision", type=Path, required=True)
    sp.add_argument("--tfds", type=Path, required=True)
    add("add", _add, "把候选追加进 datasets.toml").add_argument("ids", nargs="+")
    add("probe", _probe, "检测全部地址")
    add("report", _report, "打印汇总").add_argument("--today", default=None)
    add("build", _build, "生成网站数据").add_argument("--today", default=None)
    add("render", _render, "生成静态网站").add_argument(
        "--out", type=Path, default=store.DATA_DIR.parent / "public"
    )
    sp = add("sample", _sample, "存下返回的开头字节")
    sp.add_argument("url")
    sp.add_argument("--out", type=Path, required=True)
    return p


def _candidates(args) -> int:
    tv, manual = seed.torchvision_candidates(args.torchvision)
    cands = seed.merge(tv + seed.tfds_candidates(args.tfds))
    store.save_candidates(cands, args.data_dir)
    print(f"候选 {len(cands)} 个（torchvision {len(tv)} 个模块）。需要手工补的地址：")
    for m in manual:
        print("  " + m)
    return 0


def _add(args) -> int:
    cands = {c.id: c for c in store.load_candidates(args.data_dir)}
    unknown = [i for i in args.ids if i not in cands]
    if unknown:
        print("候选里没有：" + "、".join(unknown))
        return 1
    path = args.data_dir / "datasets.toml"
    existing = {d.id for d in store.load_datasets(path)} if path.exists() else set()
    for i in args.ids:
        if i in existing:
            print(f"已存在，跳过：{i}")
    cfg = load_config()
    new = [seed.to_dataset(cands[i], cfg) for i in dict.fromkeys(args.ids) if i not in existing]
    store.append_datasets(new, path)
    print(f"追加 {len(new)} 个。请在 datasets.toml 里补 name 和 homepage。")
    return 0


def _probe(args) -> int:
    cfg = load_config()
    datasets = store.load_datasets(args.data_dir / "datasets.toml")
    urls = list(dict.fromkeys(f.url for d in datasets if not d.skip for f in d.files))
    checks = probe.probe_all(urls, cfg)
    store.append_checks(checks, args.data_dir)
    known = store.load_baseline(args.data_dir)
    baseline = classify.new_baseline(checks, known, datasets, cfg)
    if baseline != known:
        store.save_baseline(baseline, args.data_dir)
    print(f"检测了 {len(checks)} 个地址。")
    return 0


def _report(args) -> int:
    cfg = load_config()
    today = args.today or datetime.now(UTC).strftime("%Y-%m-%d")
    datasets = store.load_datasets(args.data_dir / "datasets.toml")
    checks = store.load_checks(store.recent_months(today, _REPORT_MONTHS), args.data_dir)
    md = report.summarize(
        datasets, _states(datasets, checks, args.data_dir, cfg, today), _last_checks(checks), today
    )
    print(md)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md)
    return 0


def _build(args) -> int:
    cfg = load_config()
    today = args.today or datetime.now(UTC).strftime("%Y-%m-%d")
    datasets = store.load_datasets(args.data_dir / "datasets.toml")
    checks = store.load_checks(store.recent_months(today, _REPORT_MONTHS), args.data_dir)
    site = build.build_site(
        datasets, checks, store.load_baseline(args.data_dir), cfg, today, _REPORT_DAYS
    )
    out = args.data_dir / "site" / "status.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(site, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已生成 {out}（{len(site['datasets'])} 个数据集，{len(site['events'])} 条事件）")
    return 0


def _render(args) -> int:
    site = json.loads((args.data_dir / "site" / "status.json").read_text(encoding="utf-8"))
    render.render_site(site, args.out)
    print(f"已生成 {args.out}")
    return 0


def _states(datasets: list[Dataset], checks: list[Check], data_dir: Path, cfg, today: str):
    baseline = store.load_baseline(data_dir)
    expected = {
        f.url: f.size if f.size is not None else baseline.get(f.url)
        for d in datasets
        if not d.skip
        for f in d.files
    }
    start = (date.fromisoformat(today) - timedelta(days=_REPORT_DAYS - 1)).isoformat()
    days = classify.daily(checks, expected, cfg, start, today)
    return [
        classify.dataset_state(
            d, [] if d.skip else [classify.file_state(f.url, days[f.url], cfg) for f in d.files]
        )
        for d in datasets
    ]


def _last_checks(checks: list[Check]) -> dict[str, Check]:
    """每个地址最后一次检测（文件里按时间顺序追加，后出现的覆盖先出现的）。"""
    out: dict[str, Check] = {}
    for c in sorted(checks, key=lambda c: (c.date, c.time)):
        out[c.url] = c
    return out


def _sample(args) -> int:
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(probe.fetch_head(args.url, load_config()))
    print(f"已存：{args.out}")
    return 0
