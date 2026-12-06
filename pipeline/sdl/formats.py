"""按扩展名推断应有的文件格式，按文件开头的固定字节认出实际格式。纯函数。"""

from __future__ import annotations

from urllib.parse import urlsplit

# 扩展名 → 格式。长的写在前面（.tar.gz 要先于 .gz 匹配）
_EXTENSIONS = (
    (".tar.gz", "gzip"),
    (".tar.bz2", "bzip2"),
    (".tar.xz", "xz"),
    (".tgz", "gzip"),
    (".gz", "gzip"),
    (".bz2", "bzip2"),
    (".xz", "xz"),
    (".zip", "zip"),
    (".7z", "7z"),
    (".tar", "tar"),
    (".h5", "hdf5"),
    (".hdf5", "hdf5"),
    (".npy", "npy"),
    (".parquet", "parquet"),
    (".txt", "text"),
    (".csv", "text"),
    (".tsv", "text"),
    (".json", "text"),
    (".jsonl", "text"),
)

# 开头字节 → 格式
_MAGIC = (
    (b"PK\x03\x04", "zip"),
    (b"PK\x05\x06", "zip"),  # 空 zip
    (b"\x1f\x8b", "gzip"),
    (b"BZh", "bzip2"),
    (b"\xfd7zXZ\x00", "xz"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"\x89HDF\r\n\x1a\n", "hdf5"),
    (b"\x93NUMPY", "npy"),
    (b"PAR1", "parquet"),
)
_TAR_OFFSET = 257  # tar 文件在第 257 字节处写着 "ustar"


def expected_kind(url: str) -> str | None:
    path = urlsplit(url).path.lower()
    for ext, kind in _EXTENSIONS:
        if path.endswith(ext):
            return kind
    return None


def detect(head: bytes, content_type: str) -> str:
    """先看文件本身的开头字节，再看返回信息里的类型。

    有的服务器把压缩包、CSV 也标成 text/html，只信返回信息会把能下的文件误判成网页。
    """
    for magic, kind in _MAGIC:
        if head.startswith(magic):
            return kind
    if head[_TAR_OFFSET : _TAR_OFFSET + 5] == b"ustar":
        return "tar"
    start = head.lstrip()[:9].lower()
    if start.startswith(b"<!doctype") or start.startswith(b"<html"):
        return "html"
    if "text/html" in content_type.lower() and start.startswith(b"<"):
        return "html"
    return "unknown"


def compatible(expected: str | None, detected: str) -> bool:
    """返回的是网页，或者认出来是另一种格式，才算对不上。

    认不出格式（unknown）不算对不上：老式 tar 等文件开头没有固定标记。
    """
    if detected == "html":
        return False
    if expected is None or expected == "text" or detected == "unknown":
        return True
    return expected == detected
