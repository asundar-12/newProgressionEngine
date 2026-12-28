from datetime import date as DateType
from uuid import UUID
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from datetime import date as DateType_
from app.models.workout import (
    Session as WorkoutSession,
    ExerciseEntry,
    Set as WorkoutSet,
    Exercise,
    ExerciseAlias,
    Program,
    TrainingBlock,
)
from app.models.preferences import UserPreferences
from app.schemas.workout import SessionCreate
from app.services.progression.base import SessionData, SetData, UserProfile


async def create_session(
    db: AsyncSession,
    user_id: UUID,
    data: SessionCreate,
) -> WorkoutSession:
    """
    Persist a full workout session — Session, ExerciseEntry[], and Set[] —
    in a single transaction. Flushes after each parent record to get PKs
    before writing child records that reference them.
    """
    db_session = WorkoutSession(
        training_block_id=data.training_block_id,
        user_id=user_id,
        date=data.date,
        notes=data.notes,
        metadata_=data.metadata,
    )
    db.add(db_session)
    await db.flush()  # write Session row, get db_session.id

    for entry_data in data.exercises:
        entry = ExerciseEntry(
            session_id=db_session.id,
            exercise_id=entry_data.exercise_id,
            order_index=entry_data.order_index,
        )
        db.add(entry)
        await db.flush()  # write ExerciseEntry row, get entry.id

        for set_data in entry_data.sets:
            db_set = WorkoutSet(
                exercise_entry_id=entry.id,
                set_number=set_data.set_number,
                weight=set_data.weight,
                reps=set_data.reps,
                rpe=set_data.rpe,
                rir=set_data.rir,
                metadata_=set_data.metadata,
            )
            db.add(db_set)

    await db.flush()
    return db_session


async def get_session_by_id(
    db: AsyncSession,
    session_id: UUID,
    user_id: UUID,
) -> WorkoutSession | None:
    """Fetch a single session with all exercise entries and sets eagerly loaded."""
    result = await db.execute(
        select(WorkoutSession)
        .where(
            WorkoutSession.id == session_id,
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted == False,
        )
        .options(
            selectinload(WorkoutSession.exercise_entries).selectinload(ExerciseEntry.sets)
        )
    )
    return result.scalar_one_or_none()


async def list_sessions(
    db: AsyncSession,
    user_id: UUID,
    skip: int = 0,
    limit: int = 20,
) -> list[WorkoutSession]:
    """
    Paginated session list, most recent first.
    Loads exercise_entries (without sets) so exercise_count can be
    derived from len(session.exercise_entries) in the route handler.
    """
    result = await db.execute(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user_id, WorkoutSession.deleted == False)
        .options(selectinload(WorkoutSession.exercise_entries))
        .order_by(WorkoutSession.date.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all())


async def list_exercises(
    db: AsyncSession,
    search: str | None = None,
) -> list[Exercise]:
    """
    Return all exercises with muscle_group and aliases loaded.
    If search is provided, filters by canonical name or alias (case-insensitive).
    Uses a separate selectinload for aliases so the outerjoin used for filtering
    does not inflate result rows.
    """
    q = (
        select(Exercise)
        .options(
            selectinload(Exercise.muscle_group),
            selectinload(Exercise.aliases),
        )
    )
    if search:
        q = (
            q.outerjoin(Exercise.aliases)
            .where(
                or_(
                    Exercise.canonical_name.ilike(f"%{search}%"),
                    ExerciseAlias.alias_name.ilike(f"%{search}%"),
                )
            )
            .distinct()
        )
    result = await db.execute(q)
    return list(result.scalars().unique().all())


async def get_exercise_history(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    limit: int = 20,
) -> list[SessionData]:
    """
    Load the most recent N sessions for a user/exercise pair, oldest first.
    Returns a list of SessionData ready for the progression engine.
    """
    result = await db.execute(
        select(WorkoutSession)
        .join(WorkoutSession.exercise_entries)
        .where(
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted == False,
            ExerciseEntry.exercise_id == exercise_id,
            ExerciseEntry.deleted == False,
        )
        .options(
            selectinload(WorkoutSession.exercise_entries).selectinload(ExerciseEntry.sets)
        )
        .order_by(WorkoutSession.date.asc())
        .limit(limit)
        .distinct()
    )
    sessions = list(result.scalars().unique().all())

    history: list[SessionData] = []
    for session in sessions:
        for entry in session.exercise_entries:
            if entry.exercise_id == exercise_id and not entry.deleted:
                sets = [
                    SetData(
                        set_number=s.set_number,
                        weight=s.weight,
                        reps=s.reps,
                        rpe=s.rpe,
                        rir=s.rir,
                    )
                    for s in entry.sets
                    if not s.deleted
                ]
                if sets:
                    history.append(SessionData(
                        session_id=session.id,
                        date=session.date,
                        sets=sets,
                    ))
                break  # one entry per exercise per session
    return history


async def get_exercise_chart_data(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    start_date: DateType | None = None,
    end_date: DateType | None = None,
) -> list[dict]:
    """
    Return per-session aggregated metrics for charting.
    Each point: {date, weight, volume, estimated_1rm}.
    Ordered oldest → newest.
    """
    q = (
        select(WorkoutSession)
        .join(WorkoutSession.exercise_entries)
        .where(
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted == False,
            ExerciseEntry.exercise_id == exercise_id,
            ExerciseEntry.deleted == False,
        )
        .options(
            selectinload(WorkoutSession.exercise_entries).selectinload(ExerciseEntry.sets)
        )
        .order_by(WorkoutSession.date.asc())
        .distinct()
    )
    if start_date:
        q = q.where(WorkoutSession.date >= start_date)
    if end_date:
        q = q.where(WorkoutSession.date <= end_date)

    result = await db.execute(q)
    sessions = list(result.scalars().unique().all())

    points = []
    for session in sessions:
        for entry in session.exercise_entries:
            if entry.exercise_id == exercise_id and not entry.deleted:
                active_sets = [s for s in entry.sets if not s.deleted]
                if not active_sets:
                    break
                volume = sum(s.weight * s.reps for s in active_sets)
                best_1rm = max(
                    s.weight * (1 + s.reps / 30) for s in active_sets
                )
                max_weight = max(s.weight for s in active_sets)
                points.append({
                    "date": session.date,
                    "weight": max_weight,
                    "volume": round(volume, 2),
                    "estimated_1rm": round(best_1rm, 2),
                })
                break
    return points


async def get_or_create_default_block(
    db: AsyncSession,
    user_id: UUID,
) -> TrainingBlock:
    """
    Return the user's most recent active training block.
    Creates a default 'General Training' program + block if none exist.
    """
    result = await db.execute(
        select(TrainingBlock)
        .join(Program, TrainingBlock.program_id == Program.id)
        .where(Program.user_id == user_id, Program.deleted == False, TrainingBlock.deleted == False)
        .order_by(TrainingBlock.created_at.desc())
        .limit(1)
    )
    block = result.scalar_one_or_none()
    if block is not None:
        return block

    program = Program(user_id=user_id, name="General Training")
    db.add(program)
    await db.flush()

    block = TrainingBlock(
        program_id=program.id,
        name="Default Block",
        start_date=DateType_.today(),
    )
    db.add(block)
    await db.commit()
    await db.refresh(block)
    return block


async def get_rule_config(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
) -> dict:
    """
    Load the rule config for a specific exercise from UserPreferences.
    Falls back to linear progression defaults if no preferences are set.
    """
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        return {"rule_name": "linear"}
    rule_configurations = prefs.rule_configurations or {}
    return rule_configurations.get(str(exercise_id), {"rule_name": "linear"})


async def save_rule_config(
    db: AsyncSession,
    user_id: UUID,
    exercise_id: UUID,
    rule_config: dict,
) -> None:
    """
    Store the rule config for one exercise, leaving other exercises unchanged.
    Creates the preferences row if the user has none.
    """
    # Row lock: two saves for different exercises must not overwrite each other
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id).with_for_update()
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        prefs = UserPreferences(user_id=user_id, rule_configurations={})
        db.add(prefs)
    # Assign a new dict — SQLAlchemy doesn't detect in-place JSONB changes
    prefs.rule_configurations = {**(prefs.rule_configurations or {}), str(exercise_id): rule_config}
    await db.commit()


async def exercise_exists(db: AsyncSession, exercise_id: UUID) -> bool:
    """Return True if the exercise is in the catalogue."""
    return await db.get(Exercise, exercise_id) is not None


async def export_user_data(db: AsyncSession, user_id: UUID) -> dict:
    """
    Return all of a user's workout data as a hierarchical dict.
    Includes soft-deleted records so the export is complete.
    Ordered: sessions newest-first, entries by order_index, sets by set_number.
    """
    result = await db.execute(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user_id)
        .options(
            selectinload(WorkoutSession.exercise_entries).selectinload(ExerciseEntry.sets)
        )
        .order_by(WorkoutSession.date.desc())
    )
    sessions = list(result.scalars().unique().all())

    return {
        "user_id": str(user_id),
        "sessions": [
            {
                "id": str(s.id),
                "date": s.date.isoformat(),
                "notes": s.notes,
                "deleted": s.deleted,
                "created_at": s.created_at.isoformat(),
                "exercises": [
                    {
                        "id": str(e.id),
                        "exercise_id": str(e.exercise_id),
                        "order_index": e.order_index,
                        "deleted": e.deleted,
                        "sets": [
                            {
                                "id": str(st.id),
                                "set_number": st.set_number,
                                "weight": st.weight,
                                "reps": st.reps,
                                "rpe": st.rpe,
                                "rir": st.rir,
                                "deleted": st.deleted,
                                "created_at": st.created_at.isoformat(),
                            }
                            for st in sorted(e.sets, key=lambda x: x.set_number)
                        ],
                    }
                    for e in sorted(s.exercise_entries, key=lambda x: x.order_index)
                ],
            }
            for s in sessions
        ],
    }


async def get_user_profile(db: AsyncSession, user_id: UUID) -> UserProfile:
    """
    Load a UserProfile from UserPreferences.
    Returns a default profile with all optional fields as None if no row exists.
    """
    result = await db.execute(
        select(UserPreferences).where(UserPreferences.user_id == user_id)
    )
    prefs = result.scalar_one_or_none()
    if prefs is None:
        return UserProfile()
    return UserProfile(
        experience_level=prefs.experience_level or "beginner",
        age=prefs.age,
        sex=prefs.sex,
        body_weight_kg=prefs.body_weight_kg,
        training_frequency_per_week=prefs.training_frequency_per_week,
        primary_goal=prefs.primary_goal,
    )
