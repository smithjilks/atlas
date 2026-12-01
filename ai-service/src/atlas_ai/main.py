"""ASGI entry point."""

from fastapi import FastAPI

from atlas_ai.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Settings are injected so tests can override them."""
    settings = settings or get_settings()
    app = FastAPI(title="Atlas AI service")

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "UP", "service": settings.service_name}

    return app


app = create_app()
