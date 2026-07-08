import pytest
import httpx

from codescan_mcp.http_client import create_client, create_unauthenticated_client


class TestCreateClient:
    """驗證 HTTP client 工廠函式。"""

    def test_returns_async_client(self):
        client = create_client(
            base_url="https://confluence.test.com",
            token="my-token",
        )
        assert isinstance(client, httpx.AsyncClient)

    def test_base_url_set(self):
        client = create_client(
            base_url="https://confluence.test.com",
            token="my-token",
        )
        assert str(client.base_url) == "https://confluence.test.com"

    def test_auth_header_set(self):
        client = create_client(
            base_url="https://api.test.com",
            token="secret-token",
        )
        assert client.headers["Authorization"] == "Bearer secret-token"

    def test_proxy_set(self):
        client = create_client(
            base_url="https://api.test.com",
            token="t",
            proxy_url="http://proxy:8080",
        )
        # httpx 的 proxy 設定透過 _mounts 驗證較困難，
        # 這裡只確認 client 建立成功且可用
        assert isinstance(client, httpx.AsyncClient)

    def test_no_proxy(self):
        client = create_client(
            base_url="https://api.test.com",
            token="t",
            proxy_url=None,
        )
        assert isinstance(client, httpx.AsyncClient)


class TestCreateUnauthenticatedClient:
    """驗證不帶認證的 client 工廠函式。"""

    def test_no_auth_header(self):
        client = create_unauthenticated_client(base_url="https://cx.test.com")
        assert "Authorization" not in client.headers
        assert str(client.base_url) == "https://cx.test.com"


class TestIgnoresAmbientProxy:
    """client 不得繼承環境變數 proxy。

    Checkmarx / SonarQube 皆為內網主機，公司 HTTPS_PROXY（fwgate）會對內網
    HTTPS 主機做 SSL inspection 並回 403。httpx trust_env 預設 True，proxy=None
    時會回頭讀環境 HTTPS_PROXY → 內網請求被導去 proxy 而失敗。故工廠建立的
    client 一律 trust_env=False（直連內網）。
    """

    def test_unauthenticated_client_disables_trust_env(self, monkeypatch):
        monkeypatch.setenv("HTTPS_PROXY", "http://fwgate.pcdc.com.tw:8080")
        monkeypatch.setenv("HTTP_PROXY", "http://fwgate.pcdc.com.tw:8080")
        client = create_unauthenticated_client(base_url="https://cx.test.com")
        assert client.trust_env is False

    def test_authenticated_client_disables_trust_env(self, monkeypatch):
        monkeypatch.setenv("HTTPS_PROXY", "http://fwgate.pcdc.com.tw:8080")
        monkeypatch.setenv("HTTP_PROXY", "http://fwgate.pcdc.com.tw:8080")
        client = create_client(base_url="https://api.test.com", token="t")
        assert client.trust_env is False
