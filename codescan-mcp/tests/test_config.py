import os
from codescan_mcp.config import load_config


def test_load_config_expands_env_and_parses(tmp_path, monkeypatch):
    monkeypatch.setenv("SONARQUBE_TOKEN", "sqp_secret")
    monkeypatch.setenv("MEND_USER_KEY", "mend_uk")
    monkeypatch.setenv("CX_CLIENT_SECRET", "cx_sec")
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "checkmarx:\n"
        "  baseUrl: https://cx.example\n"
        "  clientSecret: ${CX_CLIENT_SECRET}\n"
        "sonarqube:\n"
        "  baseUrl: http://sonar.example:9000\n"
        "  token: ${SONARQUBE_TOKEN}\n"
        "whitesource:\n"
        "  workDir: C:/ws-bin\n"
        "  userKey: ${MEND_USER_KEY}\n",
        encoding="utf-8",
    )
    cfg = load_config(str(cfg_file))
    assert cfg.sonarqube.token.get_secret_value() == "sqp_secret"
    assert cfg.whitesource.userKey.get_secret_value() == "mend_uk"
    assert cfg.whitesource.agentJar == "wss-unified-agent.jar"   # 預設值
    assert cfg.checkmarx.clientSecret.get_secret_value() == "cx_sec"
    assert "sqp_secret" not in repr(cfg.sonarqube)               # SecretStr 不外洩


def test_missing_sections_default_to_none(tmp_path, monkeypatch):
    monkeypatch.setenv("SONARQUBE_TOKEN", "sqp_secret")
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "sonarqube:\n"
        "  baseUrl: http://sonar.example:9000\n"
        "  token: ${SONARQUBE_TOKEN}\n",
        encoding="utf-8",
    )
    cfg = load_config(str(cfg_file))
    assert cfg.sonarqube is not None
    assert cfg.checkmarx is None
    assert cfg.whitesource is None
    assert cfg.proxy is None


def test_load_config_missing_file_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        load_config(str(tmp_path / "nonexistent.yaml"))
