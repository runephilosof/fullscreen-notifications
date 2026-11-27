from fullscreen_notifications import config as config_mod


def _point_config_at(monkeypatch, tmp_path):
    config_dir = tmp_path / "fullscreen-notifications"
    config_file = config_dir / "config.yaml"
    monkeypatch.setattr(config_mod, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(config_mod, "CONFIG_FILE", config_file)
    return config_dir, config_file


def test_ensure_default_config_creates_file(tmp_path, monkeypatch):
    _point_config_at(monkeypatch, tmp_path)
    path = config_mod.ensure_default_config()
    assert path.exists()


def test_ensure_default_config_does_not_overwrite_existing(tmp_path, monkeypatch):
    config_dir, config_file = _point_config_at(monkeypatch, tmp_path)
    config_dir.mkdir(parents=True)
    config_file.write_text("poll_interval_seconds: 42\n")
    config_mod.ensure_default_config()
    assert "42" in config_file.read_text()


def test_load_config_defaults(tmp_path, monkeypatch):
    _point_config_at(monkeypatch, tmp_path)
    cfg = config_mod.load_config()
    assert cfg.poll_interval_seconds == 60
    assert cfg.lead_time_seconds == 60
    assert cfg.ignore_all_day_events is True
    assert cfg.excluded_calendar_uids == []
    assert cfg.ignore_keywords == []


def test_load_config_reads_custom_values(tmp_path, monkeypatch):
    config_dir, config_file = _point_config_at(monkeypatch, tmp_path)
    config_dir.mkdir(parents=True)
    config_file.write_text(
        "excluded_calendar_uids: ['birthdays']\n"
        "poll_interval_seconds: 30\n"
        "lead_time_seconds: 300\n"
        "ignore_all_day_events: false\n"
        "ignore_keywords: ['Focus']\n"
    )
    cfg = config_mod.load_config()
    assert cfg.excluded_calendar_uids == ["birthdays"]
    assert cfg.poll_interval_seconds == 30
    assert cfg.lead_time_seconds == 300
    assert cfg.ignore_all_day_events is False
    assert cfg.ignore_keywords == ["Focus"]


def test_load_config_enforces_minimum_poll_interval(tmp_path, monkeypatch):
    config_dir, config_file = _point_config_at(monkeypatch, tmp_path)
    config_dir.mkdir(parents=True)
    config_file.write_text("poll_interval_seconds: 1\n")
    cfg = config_mod.load_config()
    assert cfg.poll_interval_seconds == 5


def test_load_config_defaults_lead_time_for_config_written_before_it_existed(tmp_path, monkeypatch):
    config_dir, config_file = _point_config_at(monkeypatch, tmp_path)
    config_dir.mkdir(parents=True)
    config_file.write_text("poll_interval_seconds: 30\n")
    cfg = config_mod.load_config()
    assert cfg.lead_time_seconds == 60


def test_load_config_clamps_negative_lead_time_to_zero(tmp_path, monkeypatch):
    config_dir, config_file = _point_config_at(monkeypatch, tmp_path)
    config_dir.mkdir(parents=True)
    config_file.write_text("lead_time_seconds: -30\n")
    cfg = config_mod.load_config()
    assert cfg.lead_time_seconds == 0
