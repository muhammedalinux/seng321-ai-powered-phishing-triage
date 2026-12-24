"""FastAPI application factory and health endpoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from app.api.errors import install_error_handlers
from app.api.routes import api_router
from app.core.config import get_settings
from app.schemas import ErrorResponse, ReportCreate


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="AI-Assisted Phishing Triage API",
        version="1.1.0",
        description="REST API for reporting suspicious emails and managing triage cases.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    install_error_handlers(application)
    application.include_router(api_router, prefix="/api/v1")

    def custom_openapi():
        if application.openapi_schema:
            return application.openapi_schema
        schema = get_openapi(
            title=application.title,
            version=application.version,
            description=application.description,
            routes=application.routes,
        )
        schema.setdefault("components", {}).setdefault("schemas", {})["ReportCreate"] = (
            ReportCreate.model_json_schema()
        )
        schema["components"]["schemas"]["Error"] = ErrorResponse.model_json_schema()
        error_statuses = {
            ("/api/v1/auth/login", "post"): (400, 401),
            ("/api/v1/reports", "post"): (400, 401, 403, 413, 415, 500),
            ("/api/v1/reports", "get"): (400, 401),
            ("/api/v1/reports/{id}", "get"): (401, 403, 404),
            ("/api/v1/reports/{id}/analysis", "post"): (401, 403, 404, 409),
            ("/api/v1/cases", "get"): (400, 401, 403),
            ("/api/v1/cases/{id}", "get"): (401, 403, 404),
            ("/api/v1/cases/{id}", "patch"): (400, 401, 403, 404, 409),
            ("/api/v1/cases/{id}/notes", "post"): (400, 401, 403, 404),
            ("/api/v1/cases/{id}/history", "get"): (401, 403, 404),
        }
        for (path, method), statuses in error_statuses.items():
            operation = schema["paths"][path][method]
            operation["responses"].pop("422", None)
            for status in statuses:
                operation["responses"].setdefault(
                    str(status),
                    {
                        "description": "Request failed.",
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                        },
                    },
                )
        application.openapi_schema = schema
        return schema

    application.openapi = custom_openapi

    @application.get("/health", tags=["Health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "phishing-triage-backend"}

    return application


app = create_app()
