"""Token verification against a JWKS endpoint, as core publishes it."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from atlas_ai.auth import NoWorkspaceError, TokenVerifier, UnauthenticatedError

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def jwks_url():
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    body = json.dumps(
        {"keys": [{**public, "kid": "core-1", "use": "sig", "alg": "RS256"}]}
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/.well-known/jwks.json"
    server.shutdown()


def token(key=KEY, kid="core-1", **claims) -> str:
    now = int(time.time())
    payload = {
        "iss": "atlas",
        "sub": str(uuid4()),
        "tid": str(uuid4()),
        "iat": now,
        "exp": now + 60,
    }
    payload.update(claims)
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": kid})


def test_a_valid_token_names_the_user_and_workspace(jwks_url: str) -> None:
    user, tenant = uuid4(), uuid4()
    raw = token(sub=str(user), tid=str(tenant))

    caller = TokenVerifier(jwks_url, "atlas").verify(f"Bearer {raw}")

    assert (caller.user_id, caller.tenant_id, caller.token) == (user, tenant, raw)


@pytest.mark.parametrize(
    "raw",
    [
        token(exp=int(time.time()) - 10),
        token(iss="someone-else"),
        token(key=OTHER_KEY),
        "not-a-jwt",
    ],
    ids=["expired", "wrong issuer", "wrong signature", "garbage"],
)
def test_bad_tokens_are_rejected(jwks_url: str, raw: str) -> None:
    with pytest.raises(UnauthenticatedError):
        TokenVerifier(jwks_url, "atlas").verify(f"Bearer {raw}")


def test_a_missing_header_is_rejected(jwks_url: str) -> None:
    with pytest.raises(UnauthenticatedError):
        TokenVerifier(jwks_url, "atlas").verify(None)


def test_a_token_without_a_workspace_is_told_to_choose_one(jwks_url: str) -> None:
    with pytest.raises(NoWorkspaceError):
        TokenVerifier(jwks_url, "atlas").verify(f"Bearer {token(tid=None)}")
