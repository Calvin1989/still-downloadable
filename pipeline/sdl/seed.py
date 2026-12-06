"""从 torchvision、TFDS 的本地源码目录抽出候选数据集。不联网，只读文件。

抽出的是候选，要经过人工确认（cli add 后人工编辑 data/datasets.toml）才会被检测。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from urllib.parse import urlsplit

from sdl.config import Config
from sdl.formats import expected_kind
from sdl.models import Candidate, Dataset, FileEntry

_GDRIVE_ID = re.compile(r"^[0-9A-Za-z_-]{25,44}$")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")  # md5，和 Google Drive 编号并排出现，要排除
_GDRIVE_URL = "https://drive.google.com/uc?export=download&id={}"
_TV_SKIP = {"__init__.py", "utils.py", "vision.py"}
_PAGE_EXTS = (".html", ".htm", ".php", ".asp", ".aspx", ".jsp")  # 网页，不是数据文件


def normalize_id(name: str) -> str:
    return re.sub(r"[^0-9a-z]", "", name.lower())


# ---------- TFDS：校验文件里有地址和大小 ----------


def tfds_candidates(root: Path) -> list[Candidate]:
    base = root / "tensorflow_datasets"
    sources = [(p.parent.name, p) for p in sorted(base.rglob("checksums.tsv"))]
    sources += [(p.stem, p) for p in sorted((base / "url_checksums").glob("*.txt"))]
    out = []
    for name, path in sources:
        files = tuple(_checksum_lines(path))
        if files:
            out.append(Candidate(normalize_id(name), name, ("tfds",), files, _rel(path, root)))
    return out


def _checksum_lines(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("http") and parts[1].isdigit():
            yield FileEntry(parts[0], int(parts[1]))


# ---------- torchvision：从源码里的字符串常量抽 ----------


def torchvision_candidates(root: Path) -> tuple[list[Candidate], list[str]]:
    """返回 (候选, 需要手工补的地址)。"""
    out, manual = [], []
    for path in sorted((root / "torchvision" / "datasets").glob("*.py")):
        if path.name in _TV_SKIP:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        urls, notes = _urls_in(tree)
        manual += [f"{path.name}: {n}" for n in notes]
        if urls:
            files = tuple(FileEntry(u) for u in dict.fromkeys(urls))
            out.append(
                Candidate(
                    normalize_id(path.stem), path.stem, ("torchvision",), files, _rel(path, root)
                )
            )
    return out, manual


def _urls_in(tree: ast.AST) -> tuple[list[str], list[str]]:
    uses_gdrive = any(
        isinstance(n, ast.Call) and _call_name(n) == "download_file_from_google_drive"
        for n in ast.walk(tree)
    )
    in_fstring = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
    urls, notes = [], []
    for n in ast.walk(tree):
        if isinstance(n, ast.JoinedStr):
            text = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
            if text.startswith("http"):
                notes.append(text)
            continue
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)) or id(n) in in_fstring:
            continue
        s = n.value
        if s.startswith("http"):
            if "{" in s:  # 用 .format() 填的占位符，要手工展开
                notes.append(f"{s}（含占位符，要手工展开）")
            elif _looks_like_file(s):
                urls.append(s)
            elif s.endswith("/"):
                notes.append(f"{s}（目录前缀，文件名在源码别处）")
        elif uses_gdrive and _GDRIVE_ID.match(s) and not _HEX32.match(s):
            urls.append(_GDRIVE_URL.format(s))
    return urls, notes


def _looks_like_file(url: str) -> bool:
    """地址最后一段有扩展名（但不是网页），或者地址里含 download。"""
    if expected_kind(url) is not None or "download" in url:
        return True
    last = urlsplit(url).path.rsplit("/", 1)[-1].lower()
    return "." in last and not last.endswith(_PAGE_EXTS)


def _call_name(call: ast.Call) -> str:
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


# ---------- 合并、抽查、转成数据集 ----------


def merge(cands: list[Candidate]) -> list[Candidate]:
    """按 id 合并：地址去重（保留有大小的那条），库名合并排序。保持首次出现的顺序。"""
    by_id: dict[str, Candidate] = {}
    for c in cands:
        old = by_id.get(c.id)
        if old is None:
            by_id[c.id] = c
            continue
        files: dict[str, FileEntry] = {f.url: f for f in old.files}
        for f in c.files:
            if f.url not in files or files[f.url].size is None:
                files[f.url] = f
        libs = tuple(sorted(set(old.libraries) | set(c.libraries)))
        by_id[c.id] = Candidate(old.id, old.name, libs, tuple(files.values()), old.source)
    return list(by_id.values())


def sample_files(files: tuple[FileEntry, ...], n: int) -> tuple[FileEntry, ...]:
    """超过 n 个时取第一个、最后一个和中间均匀分布的 n - 2 个。"""
    if len(files) <= n:
        return files
    last = len(files) - 1
    idx = sorted({0, last, *(round(k * last / (n - 1)) for k in range(1, n - 1))})
    return tuple(files[i] for i in idx)


def to_dataset(c: Candidate, cfg: Config) -> Dataset:
    return Dataset(c.id, c.name, c.libraries, "", sample_files(c.files, cfg.shard_sample))
