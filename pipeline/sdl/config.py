"""读取 config.toml。所有阈值、名单、提示文字都从这里来。"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.toml"


@dataclass(frozen=True)
class Config:
    user_agent: str
    timeout_seconds: int
    range_bytes: int
    per_host: int
    workers: int
    dead_days: int
    long_unavailable_days: int
    shard_sample: int
    blocked_hosts: tuple[str, ...]
    gdrive_quota_markers: tuple[str, ...]
    gdrive_confirm_markers: tuple[str, ...]
    torchvision_version: str
    tfds_version: str


def load_config(path: Path = CONFIG_PATH) -> Config:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    probe, classify, seed = raw["probe"], raw["classify"], raw["seed"]
    return Config(
        user_agent=probe["user_agent"],
        timeout_seconds=probe["timeout_seconds"],
        range_bytes=probe["range_bytes"],
        per_host=probe["per_host"],
        workers=probe["workers"],
        dead_days=classify["dead_days"],
        long_unavailable_days=classify["long_unavailable_days"],
        shard_sample=seed["shard_sample"],
        blocked_hosts=tuple(classify["blocked_hosts"]),
        gdrive_quota_markers=tuple(probe["gdrive_quota_markers"]),
        gdrive_confirm_markers=tuple(probe["gdrive_confirm_markers"]),
        torchvision_version=seed["torchvision_version"],
        tfds_version=seed["tfds_version"],
    )
