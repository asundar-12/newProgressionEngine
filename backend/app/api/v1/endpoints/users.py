import csv
import io
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_current_user
from app.db.session import get_db
from app.models.preferences import UserPreferences
from app.models.user import User
from app.schemas.preferences import UserProfileRead, UserProfileUpdate
from app.services.workout_service import export_user_data

router = APIRouter()


@router.get("/profile", response_model=UserProfileRead)
async def get_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current user's profile. Creates a default row if none exists."""
    prefs = await _get_or_create_prefs(db, current_user.id)
    return UserProfileRead.model_validate(prefs)


@router.put("/profile", response_model=UserProfileRead)
async def update_profile(
    payload: UserProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update profile fields. Only provided fields are changed (partial update)."""
    prefs = await _get_or_create_prefs(db, current_user.id)

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(prefs, field, value)

    await db.commit()
    await db.refresh(prefs)
    return UserProfileRead.model_validate(prefs)


@router.get("/export")
async def export_data(
    format: str = Query("json", pattern="^(json|csv)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Export all workout data for the authenticated user.

    ?format=json  — hierarchical JSON (sessions → exercises → sets)
    ?format=csv   — flattened CSV, one row per set
    Includes soft-deleted records. Target: <10s for 1000 sessions.
    """
    data = await export_user_data(db, current_user.id)

    if format == "json":
        body = json.dumps(data, indent=2)
        return Response(
            content=body,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=workout_export.json"},
        )

    # CSV: flatten to one row per set
    def generate_csv():
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "session_id", "session_date", "session_notes", "session_deleted",
            "exercise_entry_id", "exercise_id", "order_index", "entry_deleted",
            "set_id", "set_number", "weight", "reps", "rpe", "rir",
            "set_deleted", "set_created_at",
        ])
        for session in data["sessions"]:
            for exercise in session["exercises"]:
                for s in exercise["sets"]:
                    writer.writerow([
                        session["id"], session["date"], session["notes"], session["deleted"],
                        exercise["id"], exercise["exercise_id"], exercise["order_index"], exercise["deleted"],
                        s["id"], s["set_number"], s["weight"], s["reps"],
                        s["rpe"], s["rir"], s["deleted"], s["created_at"],
                    ])
        yield buf.getvalue()

    return StreamingResponse(
        generate_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=workout_export.csv"},
    )


async def _get_or_create_prefs(db: AsyncSession, user_id) -> UserPreferences:
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        prefs = UserPreferences(user_id=user_id)
        db.add(prefs)
        await db.commit()
        await db.refresh(prefs)
    return prefs
