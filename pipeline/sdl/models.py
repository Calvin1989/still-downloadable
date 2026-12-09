"""数据结构定义。只放定义，不放逻辑。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class FileEntry:
    """数据集里的一个下载文件。"""

    url: str
    size: int | None = None  # 预期大小（字节），来自 TFDS 校验文件；没有则为空


@dataclass(frozen=True)
class Alternative:
    """官方地址失效时可以去的替代来源。"""

    platform: str  # 例如 "Hugging Face"
    url: str
    note: str = ""  # 一句说明，例如"官方新地址""需注册"


@dataclass(frozen=True)
class Dataset:
    """data/datasets.toml 里的一个数据集。"""

    id: str  # 归一化后的名字，例如 "cifar10"
    name: str  # 官方写法，例如 "CIFAR-10"
    libraries: tuple[str, ...]  # 收录它的库，例如 ("tfds", "torchvision")
    homepage: str
    files: tuple[FileEntry, ...]
    alternatives: tuple[Alternative, ...] = ()
    skip: str = ""  # 不检测的原因（需要登录等），为空表示要检测


@dataclass(frozen=True)
class Candidate:
    """从库源码里抽出来的候选数据集，还没经过人工确认。"""

    id: str
    name: str
    libraries: tuple[str, ...]
    files: tuple[FileEntry, ...]
    source: str  # 在库源码里的相对路径


@dataclass(frozen=True)
class Check:
    """一次检测一个地址时观察到的事实。只记事实，不做判断。"""

    date: str  # UTC，YYYY-MM-DD
    time: str  # UTC，HH:MM
    url: str
    http_status: int | None  # 跟随跳转之后的状态码；网络错误时为空
    final_host: str  # 跳转后最终落到的网站
    content_type: str
    total_bytes: int | None  # 文件总大小，读不到为空
    detected: str  # formats.detect 认出的格式
    head_hex: str  # 开头 16 字节的十六进制，排查用
    page_marker: str  # 返回网页里认出的固定提示："gdrive_quota" / "gdrive_confirm" / ""
    error: str  # 网络错误：dns / timeout / reset / ssl / other:<类名>，没有则为空


class Result(StrEnum):
    """一次检测的判定结果（DESIGN.md 4.2）。"""

    OK = "ok"
    CHANGED = "changed"
    NOT_FILE = "not_file"
    GONE = "gone"
    TEMPORARY = "temporary"
    BLOCKED = "blocked"
    GDRIVE_CONFIRM = "gdrive_confirm"


class Day(StrEnum):
    """一个地址某一天的状态（DESIGN.md 4.3）。"""

    UP = "up"
    UP_CHANGED = "up_changed"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"
    NO_DATA = "no_data"


@dataclass(frozen=True)
class FileState:
    """一个地址当前的状态。

    state：up / changed / failing / dead / long_unavailable / unknown
    """

    url: str
    state: str
    since: str | None  # 失效、长期无法下载、观察中开始的日子
    last_up: str | None  # 最后一次能下载的日子
    days: tuple[tuple[str, Day], ...]


@dataclass(frozen=True)
class DatasetState:
    """一个数据集当前的状态。

    state：up / changed / failing / partial / dead / long_unavailable / skipped / unknown
    """

    id: str
    state: str
    files: tuple[FileState, ...]
