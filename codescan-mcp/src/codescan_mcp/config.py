"""統一設定載入 — 從 YAML 讀取，支援 ${ENV_VAR} 環境變數展開。"""

import os
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, SecretStr


class CheckmarxConfig(BaseModel):
    baseUrl: str
    clientId: str = "resource_owner_client"
    clientSecret: SecretStr
    scope: str = "sast_rest_api"


class SonarQubeConfig(BaseModel):
    baseUrl: str
    token: SecretStr
    mvnCommand: str = "mvn"
    pollIntervalSeconds: int = 5


class WhitesourceConfig(BaseModel):
    workDir: str
    userKey: SecretStr
    agentJar: str = "wss-unified-agent.jar"
    apiUrl: str = "https://saas.whitesourcesoftware.com/api/v1.4"
    javaCommand: str = "java"


class ProxyConfig(BaseModel):
    url: str


class AppConfig(BaseModel):
    checkmarx: CheckmarxConfig | None = None
    sonarqube: SonarQubeConfig | None = None
    whitesource: WhitesourceConfig | None = None
    proxy: ProxyConfig | None = None


_ENV_VAR_PATTERN = re.compile(r"\$\{(\w+)}")


def _expand_env_vars(value: str) -> str:
    def replacer(match: re.Match) -> str:
        return os.environ.get(match.group(1), match.group(0))

    return _ENV_VAR_PATTERN.sub(replacer, value)


def _expand_dict(data: dict) -> dict:
    result = {}
    for key, value in data.items():
        if isinstance(value, dict):
            result[key] = _expand_dict(value)
        elif isinstance(value, str):
            result[key] = _expand_env_vars(value)
        else:
            result[key] = value
    return result


def load_config(config_path: str) -> AppConfig:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"設定檔不存在: {config_path}")
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return AppConfig(**_expand_dict(raw))
