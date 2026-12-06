from pathlib import Path

import pytest

from sdl.models import Candidate, FileEntry
from sdl.seed import (
    merge,
    normalize_id,
    sample_files,
    tfds_candidates,
    to_dataset,
    torchvision_candidates,
)


@pytest.fixture
def fixtures():
    return Path(__file__).parent / "fixtures" / "seed"


def test_normalize_id():
    assert normalize_id("CIFAR-10") == "cifar10"
    assert normalize_id("i_naturalist2021") == "inaturalist2021"


def test_tfds_candidates(fixtures):
    c = {x.id: x for x in tfds_candidates(fixtures / "tfds")}
    assert [f.size for f in c["foo"].files] == [100, 200]  # 注释行和空行被跳过
    assert c["foo"].source.endswith("checksums.tsv")
    assert c["bar"].files == (FileEntry("https://b.example/bar.zip", 300),)
    assert c["bar"].libraries == ("tfds",)


def test_torchvision_candidates(fixtures):
    cands, manual = torchvision_candidates(fixtures / "vision")
    byid = {x.id: x for x in cands}
    assert set(byid) == {"fakelist", "fakegdrive"}  # utils.py 跳过；fakemirror 没有完整地址
    assert [f.url for f in byid["fakegdrive"].files] == [
        "https://drive.google.com/uc?export=download&id=0B7EVK8r0v71pZjFTYXZWM3FlRnM",
        "https://drive.google.com/uc?export=download&id=1_ee_0u7vcNLOfNLegJRHmolfH5ICW-XS",
    ]
    assert [f.url for f in byid["fakelist"].files] == [
        "https://www.cs.toronto.edu/~kriz/cifar-10-python.tar.gz",
        "https://example.org/files/download?name=labels",
        "http://ufldl.stanford.edu/housenumbers/train_32x32.mat",  # 扩展名不在格式表里也要收
        "https://serre-lab.clps.brown.edu/wp-content/uploads/2013/10/hmdb51_org.rar",
    ]  # 主页 cifar.html、about.php 不收
    assert byid["fakelist"].libraries == ("torchvision",)
    assert any("{" in m and m.startswith("fakemirror.py") for m in manual)
    assert any("ossci-datasets.s3.amazonaws.com/mnist/" in m for m in manual)
    # 用 .format() 填的占位符：不能直接检测，放进手工补的列表
    assert any(m.startswith("fakelist.py") and "{split}" in m for m in manual)


def test_merge_dedupes_urls_and_unions_libraries():
    a = Candidate("cifar10", "cifar10", ("torchvision",), (FileEntry("u1"), FileEntry("u2")), "a")
    b = Candidate("cifar10", "cifar10", ("tfds",), (FileEntry("u2", 5), FileEntry("u3")), "b")
    c = Candidate("mnist", "mnist", ("tfds",), (FileEntry("m"),), "c")
    m = merge([a, c, b])
    assert [x.id for x in m] == ["cifar10", "mnist"]
    assert m[0].libraries == ("tfds", "torchvision")
    assert [f.url for f in m[0].files] == ["u1", "u2", "u3"]
    assert m[0].files[1].size == 5  # 有大小的那条优先


def test_sample_files():
    fs_ = tuple(FileEntry(f"u{i}") for i in range(100))
    got = [f.url for f in sample_files(fs_, 5)]
    assert len(got) == 5 and got[0] == "u0" and got[-1] == "u99"
    assert got == sorted(got, key=lambda u: int(u[1:]))
    assert len(set(got)) == 5
    assert sample_files(fs_[:3], 5) == fs_[:3]
    assert sample_files(fs_[:6], 5) == tuple(fs_[i] for i in (0, 1, 2, 4, 5))


def test_to_dataset_samples_files(cfg):
    c = Candidate("wiki", "wiki", ("tfds",), tuple(FileEntry(f"u{i}") for i in range(50)), "s")
    d = to_dataset(c, cfg)
    assert (d.id, d.name, d.homepage, d.skip) == ("wiki", "wiki", "", "")
    assert len(d.files) == cfg.shard_sample
