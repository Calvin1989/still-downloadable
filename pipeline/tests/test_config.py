from sdl.config import CONFIG_PATH, load_config

DEFAULT_TOML = CONFIG_PATH.read_text(encoding="utf-8")


def test_load_default_config():
    cfg = load_config()
    assert cfg.range_bytes == 4096
    assert cfg.dead_days == 3
    assert cfg.long_unavailable_days == 14
    assert cfg.per_host == 2
    assert cfg.shard_sample == 5
    assert "still-downloadable" in cfg.user_agent
    assert cfg.blocked_hosts == ()
    assert cfg.gdrive_quota_markers == ()  # 还没抓到过额度超限页的真实样例
    assert cfg.gdrive_confirm_markers == ("Virus scan warning",)


def test_load_config_from_other_file(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text(DEFAULT_TOML.replace("dead_days = 3", "dead_days = 5"), encoding="utf-8")
    assert load_config(p).dead_days == 5
