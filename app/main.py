from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.admin import router as admin_router
from app.api.routes.auth import router as auth_router
from app.api.routes.comparisons import router as comparisons_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.health import router as health_router
from app.api.routes.models import router as models_router
from app.api.routes.overview import router as overview_router
from app.api.routes.prompts import router as prompts_router
from app.api.routes.runs import router as runs_router
from app.api.routes.settings import router as settings_router
from app.api.routes.test_cases import router as test_cases_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="RedTeam Lab API",
    description="Backend API for RedTeam Lab.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(models_router, prefix="/api/v1")
app.include_router(prompts_router, prefix="/api/v1")
app.include_router(test_cases_router, prefix="/api/v1")
app.include_router(settings_router, prefix="/api/v1")
app.include_router(runs_router, prefix="/api/v1")
app.include_router(comparisons_router, prefix="/api/v1")
app.include_router(overview_router, prefix="/api/v1")
app.include_router(conversations_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
