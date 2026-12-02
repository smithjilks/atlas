"""Who is asking: the caller's token, verified with core's published keys.

The gateway verifies tokens too, but this service checks again rather than trust headers, so a
request that reaches it some other way is still authenticated.
"""

from dataclasses import dataclass
from uuid import UUID

import jwt


class UnauthenticatedError(Exception):
    pass


class NoWorkspaceError(Exception):
    """The token is valid but not scoped to a workspace."""


@dataclass(frozen=True)
class Caller:
    user_id: UUID
    tenant_id: UUID
    token: str


class TokenVerifier:
    def __init__(self, jwks_url: str, issuer: str) -> None:
        # Caches keys and refetches when a token names a key id it hasn't seen (key rotation).
        self._keys = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
        self._issuer = issuer

    def verify(self, authorization: str | None) -> Caller:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise UnauthenticatedError("Sign in to ask questions")
        token = authorization[len("bearer ") :].strip()
        try:
            key = self._keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                issuer=self._issuer,
                options={"require": ["exp", "iss", "sub"]},
            )
        except jwt.PyJWTError as error:
            raise UnauthenticatedError("Your session has expired; sign in again") from error
        tenant = claims.get("tid")
        if not tenant:
            raise NoWorkspaceError("Choose a workspace first")
        return Caller(UUID(claims["sub"]), UUID(tenant), token)
