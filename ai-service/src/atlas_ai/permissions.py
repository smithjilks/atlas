"""What a member may do in their workspace, asked of core (which owns roles and permissions)."""

import httpx2 as httpx

from atlas_ai.model_access import AccessDeniedError


class CorePermissions:
    def __init__(self, core_url: str, service_token: str, timeout: float = 5.0) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=timeout)
        self._service_token = service_token

    def for_caller(self, token: str) -> frozenset[str]:
        response = self._client.get(
            "/internal/permissions",
            headers={
                "Authorization": f"Bearer {token}",
                "X-Atlas-Service-Token": self._service_token,
            },
        )
        if response.status_code in (401, 403):
            raise AccessDeniedError("You can't act in this workspace")
        response.raise_for_status()
        return frozenset(response.json()["permissions"])

    def require(self, token: str, permission: str) -> None:
        if permission not in self.for_caller(token):
            raise AccessDeniedError("Only workspace admins can do that")
