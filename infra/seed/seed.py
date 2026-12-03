"""Loads the sample document set through the gateway, the way a user would.

Signs in as a seed user (signing up the first time), makes sure it has one workspace per folder
under documents/, uploads each folder's files to its workspace, and waits until the worker has
finished with them. Running it again uploads nothing new: files already in a workspace are skipped.
Each workspace also gets the assistant's sample company records (people, leave, expenses,
incidents), unless it has them already.

    python3 infra/seed/seed.py        # or: make seed

Settings come from the environment: ATLAS_GATEWAY_URL (default http://localhost:8080),
ATLAS_SEED_EMAIL and ATLAS_SEED_PASSWORD. Standard library only, so it runs without a venv.
"""

import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

GATEWAY = os.environ.get("ATLAS_GATEWAY_URL", "http://localhost:8080").rstrip("/")
EMAIL = os.environ.get("ATLAS_SEED_EMAIL", "seed@atlas.test")
PASSWORD = os.environ.get("ATLAS_SEED_PASSWORD", "seed documents password")
DOCUMENTS = Path(__file__).resolve().parent / "documents"
WORKSPACES = {"northwind": "Northwind Traders", "contoso": "Contoso"}
FINISHED = {"PARSED", "FAILED"}
TIMEOUT_SECONDS = 600


class ApiError(Exception):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status = status


def call(method: str, path: str, token: str | None = None, body=None, content_type=None):
    headers = {"accept": "application/json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    data = None
    if isinstance(body, dict):
        data, headers["content-type"] = json.dumps(body).encode(), "application/json"
    elif body is not None:
        data, headers["content-type"] = body, content_type
    request = urllib.request.Request(GATEWAY + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        raise ApiError(error.code, error.read().decode(errors="replace")) from None
    return json.loads(raw) if raw else None


def sign_in() -> str:
    try:
        return call("POST", "/api/auth/sign-in", body={"email": EMAIL, "password": PASSWORD})[
            "accessToken"
        ]
    except ApiError as error:
        if error.status not in (400, 401, 404):
            raise
    session = call(
        "POST",
        "/api/auth/sign-up",
        body={"email": EMAIL, "displayName": "Sample data", "password": PASSWORD},
    )
    print(f"Signed up {EMAIL}")
    return session["accessToken"]


def workspace(token: str, name: str) -> tuple[str, str]:
    """The workspace's id and a token scoped to it, creating the workspace if needed."""
    existing = {t["name"]: t["id"] for t in call("GET", "/api/tenants", token)}
    tenant_id = existing.get(name)
    if tenant_id is None:
        tenant_id = call("POST", "/api/tenants", token, {"name": name})["id"]
        print(f"Created workspace {name}")
    scoped = call("POST", "/api/auth/switch-tenant", token, {"tenantId": tenant_id})
    return tenant_id, scoped["accessToken"]


def upload(token: str, file: Path) -> None:
    boundary = uuid.uuid4().hex
    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    body = b"".join(
        [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{file.name}"\r\n'.encode(),
            f"Content-Type: {content_type}\r\n\r\n".encode(),
            file.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode(),
        ]
    )
    call("POST", "/api/documents", token, body, f"multipart/form-data; boundary={boundary}")


def wait_until_finished(token: str, filenames: set[str]) -> dict[str, str]:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while True:
        statuses = {
            d["filename"]: d["status"]
            for d in call("GET", "/api/documents", token)
            if d["filename"] in filenames
        }
        if set(statuses.values()) <= FINISHED or time.monotonic() > deadline:
            return statuses
        time.sleep(3)


def main() -> int:
    token = sign_in()
    ok = True
    for folder, name in WORKSPACES.items():
        tenant_id, scoped = workspace(token, name)
        files = sorted(p for p in (DOCUMENTS / folder).iterdir() if p.is_file())
        present = {d["filename"] for d in call("GET", "/api/documents", scoped)}
        for file in files:
            if file.name not in present:
                upload(scoped, file)
                print(f"  uploaded {name}/{file.name}")
        statuses = wait_until_finished(scoped, {f.name for f in files})
        for filename, status in sorted(statuses.items()):
            print(f"  {status:<9} {name}/{filename}")
            ok = ok and status == "PARSED"
        if not call("GET", "/api/agent/sample-data", scoped)["loaded"]:
            rows = call("POST", "/api/agent/sample-data", scoped)["rows"]
            print(f"  loaded sample company data: {rows}")
        print(f"{name}: {tenant_id}")
    print(f"\nSign in to the web app as {EMAIL} to browse them, or search from ingest-worker/:")
    print('  uv run atlas-search --tenant <workspace id> "How many days of leave do we get?"')
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ApiError, urllib.error.URLError) as error:
        sys.exit(f"Seeding failed against {GATEWAY}: {error}")
