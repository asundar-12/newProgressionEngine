from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_db

configure_logging()

# Import all models so SQLAlchemy registers them on Base.metadata before
# any relationship resolution or mapper configuration happens at startup.
import app.models.user  # noqa: F401
import app.models.workout  # noqa: F401
import app.models.preferences  # noqa: F401

settings = get_settings()

app = FastAPI(
    title="Progression Engine API",
    version="1.0.0",
    docs_url="/docs",       # Swagger UI auto-generated from route decorators
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    """
    Enhanced health check.
    Returns DB connectivity, Claude API reachability, and degraded-mode status.
    """
    # DB check
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    # Claude API / circuit breaker state — read from the singleton generator
    from app.api.v1.endpoints.progression import get_explanation_generator
    generator = get_explanation_generator()
    claude_degraded = generator.is_degraded

    overall = "ok" if (db_ok and not claude_degraded) else "degraded"

    return {
        "status": overall,
        "service": settings.app_name,
        "checks": {
            "database": "ok" if db_ok else "unreachable",
            "claude_api": "degraded" if claude_degraded else "ok",
        },
    }


from app.api.v1.endpoints import auth, workouts, progression, explanations, users

app.include_router(auth.router, prefix="/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/v1/users", tags=["users"])
app.include_router(workouts.router, prefix="/v1/workouts", tags=["workouts"])
app.include_router(progression.router, prefix="/v1/progression", tags=["progression"])
app.include_router(explanations.router, prefix="/v1/explanations", tags=["explanations"])
