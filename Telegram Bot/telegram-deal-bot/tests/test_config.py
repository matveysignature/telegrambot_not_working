import importlib

import pytest

import src.config as config_module
from src.config import Config, ConfigError


BASE_ENV = {
    "TELEGRAM_BOT_TOKEN": "test-token-not-real",
    "AUTHORIZED_TELEGRAM_USER_IDS": "111,222",
    "DESTINATION_EMAIL": "someone@example.com",
}


def _set_env(monkeypatch, overrides=None, remove=None):
    env = dict(BASE_ENV)
    if overrides:
        env.update(overrides)
    if remove:
        for key in remove:
            env.pop(key, None)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    for key in remove or []:
        monkeypatch.delenv(key, raising=False)
    # Avoid load_dotenv picking up a real .env file during tests.
    monkeypatch.setattr(config_module, "load_dotenv", lambda *a, **k: None)


def test_missing_telegram_token_raises(monkeypatch):
    _set_env(monkeypatch, remove=["TELEGRAM_BOT_TOKEN"])
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(ConfigError, match="TELEGRAM_BOT_TOKEN"):
        Config.load()


def test_missing_destination_email_raises(monkeypatch):
    _set_env(monkeypatch, remove=["DESTINATION_EMAIL"])
    monkeypatch.delenv("DESTINATION_EMAIL", raising=False)
    with pytest.raises(ConfigError, match="DESTINATION_EMAIL"):
        Config.load()


def test_empty_authorized_user_ids_raises(monkeypatch):
    _set_env(monkeypatch, overrides={"AUTHORIZED_TELEGRAM_USER_IDS": ""})
    with pytest.raises(ConfigError, match="AUTHORIZED_TELEGRAM_USER_IDS"):
        Config.load()


def test_non_numeric_authorized_user_id_raises(monkeypatch):
    _set_env(monkeypatch, overrides={"AUTHORIZED_TELEGRAM_USER_IDS": "abc,123"})
    with pytest.raises(ConfigError, match="AUTHORIZED_TELEGRAM_USER_IDS"):
        Config.load()


def test_valid_config_loads_successfully(monkeypatch):
    _set_env(monkeypatch)
    cfg = Config.load()
    assert cfg.telegram_bot_token == "test-token-not-real"
    assert cfg.authorized_user_ids == frozenset({111, 222})
    assert cfg.destination_email == "someone@example.com"
    assert cfg.max_attachment_size_bytes == 20 * 1024 * 1024


def test_custom_max_attachment_size(monkeypatch):
    _set_env(monkeypatch, overrides={"MAX_ATTACHMENT_SIZE_MB": "5"})
    cfg = Config.load()
    assert cfg.max_attachment_size_bytes == 5 * 1024 * 1024


def test_invalid_max_attachment_size_raises(monkeypatch):
    _set_env(monkeypatch, overrides={"MAX_ATTACHMENT_SIZE_MB": "not-a-number"})
    with pytest.raises(ConfigError, match="MAX_ATTACHMENT_SIZE_MB"):
        Config.load()
