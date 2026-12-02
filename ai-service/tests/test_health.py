from fastapi.testclient import TestClient

from atlas_ai.config import Settings
from atlas_ai.main import create_app


def test_health_reports_up() -> None:
    client = TestClient(create_app(Settings(service_name="ai-test", consul_enabled=False)))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "UP", "service": "ai-test"}
