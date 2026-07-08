# tests/test_config_sonarqube.py
from codescan_mcp.config import load_config


def test_sonarqube_section_optional(tmp_path):
    """sonarqube 未設定時 AppConfig.sonarqube == None。"""
    import yaml
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.dump({}), encoding="utf-8")
    cfg = load_config(str(cfg_path))
    assert cfg.sonarqube is None


def test_sonarqube_loads_with_env_var(monkeypatch, tmp_path):
    """sonarqube section 走 ${ENV_VAR} 展開。"""
    import yaml
    monkeypatch.setenv("SONARQUBE_TOKEN", "sqp_test_token")
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.dump({
        "sonarqube": {
            "baseUrl": "http://sonar.example:9000",
            "token": "${SONARQUBE_TOKEN}",
        },
    }), encoding="utf-8")
    cfg = load_config(str(cfg_path))
    assert cfg.sonarqube is not None
    assert cfg.sonarqube.baseUrl == "http://sonar.example:9000"
    assert cfg.sonarqube.token.get_secret_value() == "sqp_test_token"
    assert cfg.sonarqube.mvnCommand == "mvn"
    assert cfg.sonarqube.pollIntervalSeconds == 5
