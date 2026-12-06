import pytest

from sdl.formats import compatible, detect, expected_kind


@pytest.mark.parametrize(
    "url,kind",
    [
        ("https://a/cifar-10-python.tar.gz", "gzip"),
        ("https://a/x.tgz", "gzip"),
        ("https://a/x.zip?download=1", "zip"),
        ("https://a/x.tar", "tar"),
        ("https://a/x.tar.bz2", "bzip2"),
        ("https://a/x.h5", "hdf5"),
        ("https://a/x.csv", "text"),
        ("https://a/X.ZIP", "zip"),
        ("https://drive.google.com/uc?export=download&id=0B7EVK8r0v71pZjFTYXZWM3FlRnM", None),
        ("https://a/data", None),
    ],
)
def test_expected_kind(url, kind):
    assert expected_kind(url) == kind


@pytest.mark.parametrize(
    "head,ctype,kind",
    [
        (b"PK\x03\x04rest", "application/zip", "zip"),
        (b"\x1f\x8b\x08\x00", "application/octet-stream", "gzip"),
        (b"BZh91AY", "", "bzip2"),
        (b"\xfd7zXZ\x00", "", "xz"),
        (b"7z\xbc\xaf\x27\x1c", "", "7z"),
        (b"\x89HDF\r\n\x1a\n", "", "hdf5"),
        (b"\x93NUMPY", "", "npy"),
        (b"PAR1", "", "parquet"),
        (b"\x00" * 257 + b"ustar\x00", "", "tar"),
        (b"  \n<!DOCTYPE html><html>", "application/octet-stream", "html"),
        (b"<div>hello</div>", "text/html; charset=utf-8", "html"),
        (b"a,b,c\n1,2,3", "text/csv", "unknown"),
        (b"", "", "unknown"),
    ],
)
def test_detect(head, ctype, kind):
    assert detect(head, ctype) == kind


def test_compatible():
    assert compatible("gzip", "gzip")
    assert compatible(None, "unknown")
    assert compatible("text", "unknown")
    assert not compatible("gzip", "html")
    assert not compatible(None, "html")
    assert not compatible("zip", "gzip")


def test_magic_bytes_win_over_wrong_content_type():
    # 有的服务器把压缩包也标成 text/html；看文件本身，不信返回信息里的类型
    assert detect(b"PK\x03\x04rest", "text/html") == "zip"
    assert detect(b"\x1f\x8b\x08\x00", "text/html; charset=iso-8859-1") == "gzip"


def test_plain_text_labelled_html_is_not_a_web_page():
    assert detect(b"a,b,c\n1,2,3", "text/html") == "unknown"


def test_unrecognized_bytes_are_not_a_mismatch():
    # 老式 tar 没有 "ustar" 标记，认不出格式不等于不是数据文件（首轮实测：PASCAL VOC）
    assert compatible("tar", "unknown")
    assert compatible("gzip", "unknown")
    assert not compatible("zip", "gzip")  # 认出来是另一种格式，才算对不上
