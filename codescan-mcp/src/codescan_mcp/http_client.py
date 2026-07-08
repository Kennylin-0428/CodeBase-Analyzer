"""統一 HTTP client 工廠 — 注入 proxy、timeout、verify 等共用預設。"""

import httpx


def create_client(
    base_url: str,
    token: str,
    proxy_url: str | None = None,
) -> httpx.AsyncClient:
    """靜態 Bearer token 用（SonarQube）。"""
    return _build_client(
        base_url=base_url,
        headers={"Authorization": f"Bearer {token}"},
        proxy_url=proxy_url,
    )


def create_unauthenticated_client(
    base_url: str,
    proxy_url: str | None = None,
) -> httpx.AsyncClient:
    """認證由 provider 自己動態處理（Checkmarx OAuth2 password grant）。"""
    return _build_client(
        base_url=base_url,
        headers={},
        proxy_url=proxy_url,
    )


def _build_client(
    base_url: str,
    headers: dict,
    proxy_url: str | None,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=base_url,
        headers=headers,
        proxy=proxy_url,
        timeout=30.0,
        verify=False,
        # 內網主機（Checkmarx/SonarQube）不得繼承環境 HTTPS_PROXY：
        # 公司 fwgate proxy 會對內網 HTTPS 主機 SSL inspect 後回 403。
        trust_env=False,
    )
