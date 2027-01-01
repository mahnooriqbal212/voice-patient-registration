"""FastAPI application entry point."""

from fastapi import FastAPI

from app.routers import health


def create_app() -> FastAPI:
    """Build the application and attach its routers."""
    application = FastAPI(
        title="Voice Patient Registration",
        description="REST API and voice agent webhooks for patient registration.",
        version="1.0.0",
    )
    application.include_router(health.router)
    return application


app = create_app()
