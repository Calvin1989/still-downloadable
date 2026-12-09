"""检查人工维护的 data/datasets.toml 本身。"""

from sdl.store import DATA_DIR, load_datasets


def test_problem_datasets_alternatives_are_well_formed():
    datasets = load_datasets(DATA_DIR / "datasets.toml")
    alts = [(d.id, a) for d in datasets for a in d.alternatives]
    assert len({i for i, _ in alts}) >= 15  # 第一批：有问题的数据集里至少 15 个配了替代来源
    for id_, a in alts:
        assert a.url.startswith(("https://", "http://")), id_
        assert a.platform.strip(), id_
        assert a.note.count(" / ") == 1, id_  # "中文 / English"，网站按语言各取一半
    for d in datasets:
        urls = [a.url for a in d.alternatives]
        assert len(urls) == len(set(urls)), d.id


def test_ids_are_unique():
    ids = [d.id for d in load_datasets(DATA_DIR / "datasets.toml")]
    assert len(ids) == len(set(ids))
