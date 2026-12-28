from datetime import date as DateType
from functools import lru_cache
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.photo_parse import PhotoParseResponse
from app.schemas.workout import (
    ExerciseHistoryPoint,
    ExerciseResponse,
    SessionCreate,
    SessionListResponse,
    SessionResponse,
)
from app.services.photo_parser import PhotoParser
from app.services.workout_service import (
    create_session,
    get_exercise_chart_data,
    get_or_create_default_block,
    get_session_by_id,
    list_exercises,
    list_sessions,
)

router = APIRouter()

ALLOWED_PHOTO_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


@lru_cache()
def get_photo_parser() -> PhotoParser:
    """
    Singleton photo parser — shared across requests so the circuit breaker
    state persists for the lifetime of the process, mirroring
    get_explanation_generator() in progression.py.
    """
    return PhotoParser()


@router.get("/active-block")
async def get_active_block(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Return the authenticated user's most recent active training block ID.
    Auto-creates a default program + block if the user has none.
    Used by the frontend WorkoutLogger to resolve the required training_block_id.
    """
    block = await get_or_create_default_block(db, current_user.id)
    return {"id": str(block.id), "name": block.name}


@router.post("/sessions", response_model=SessionResponse, status_code=201)
async def create_workout_session(
    data: SessionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Create a new workout session with exercises and sets.
    Persists Session → ExerciseEntry[] → Set[] in a single transaction.
    """
    db_session = await create_session(db, current_user.id, data)
    session = await get_session_by_id(db, db_session.id, current_user.id)
    return session


@router.post("/sessions/photo", response_model=PhotoParseResponse)
async def parse_workout_photo(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    parser: PhotoParser = Depends(get_photo_parser),
):
    """
    Vision-parse a workout photo into a DRAFT session for user confirmation.

    Never writes to Session/ExerciseEntry/Set. The frontend must show the
    returned draft for review/editing, then POST the confirmed result to
    POST /sessions as a normal SessionCreate. This endpoint is a deliberate,
    isolated exception to the "Claude is explanation-only" rule — see the
    Architectural Decision in CHANGELOG.md.
    """
    if file.content_type not in ALLOWED_PHOTO_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported image type")

    contents = await file.read()
    settings = get_settings()
    if len(contents) > settings.photo_max_bytes:
        raise HTTPException(status_code=413, detail="Image too large")

    exercises = await list_exercises(db)
    draft = await parser.parse_photo(contents, file.content_type, exercises)
    return PhotoParseResponse(draft=draft)


@router.get("/sessions", response_model=list[SessionListResponse])
async def get_sessions(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Paginated session list for the authenticated user, ordered most recent first."""
    sessions = await list_sessions(db, current_user.id, skip, limit)
    return [
        SessionListResponse(
            id=s.id,
            date=s.date,
            notes=s.notes,
            exercise_count=len(s.exercise_entries),
            created_at=s.created_at,
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch a single session with all exercise entries and sets."""
    session = await get_session_by_id(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.get("/exercises/{exercise_id}/history", response_model=list[ExerciseHistoryPoint])
async def get_exercise_history(
    exercise_id: UUID,
    start_date: DateType | None = Query(None),
    end_date: DateType | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Per-session aggregated metrics for charting: weight, volume, estimated 1RM.
    Ordered oldest → newest. Optional date range filtering.
    """
    points = await get_exercise_chart_data(db, current_user.id, exercise_id, start_date, end_date)
    return [ExerciseHistoryPoint(**p) for p in points]


@router.get("/exercises", response_model=list[ExerciseResponse])
async def get_exercises(
    search: str | None = Query(None, description="Filter by name or alias (case-insensitive)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return all exercises with muscle group and aliases.
    Pass ?search=squat to filter by canonical name or any alias.
    No auth required — exercise catalogue is public.
    """
    exercises = await list_exercises(db, search)
    return [
        ExerciseResponse(
            id=e.id,
            canonical_name=e.canonical_name,
            muscle_group=e.muscle_group.name,
            aliases=[a.alias_name for a in e.aliases],
        )
        for e in exercises
    ]
