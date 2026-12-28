"""
Integration tests for choosing a progression rule per exercise.

Needs a Postgres database: set TEST_DATABASE_URL (postgresql+asyncpg://...) to run them.
Everything, including table creation, happens in one transaction that is rolled back.
Claude is replaced with a stub, so no external calls are made.
"""
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.v1.endpoints.progression import get_explanation_generator
from app.db.session import Base, get_db
from app.main import app
from app.models.workout import Exercise, MuscleGroup

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set")


class Api:
    """A logged-in user plus two exercises to configure."""

    def __init__(self, client: AsyncClient, squat: str, curl: str):
        self.client, self.squat, self.curl = client, squat, curl
        self.headers: dict = {}

    async def login_new_user(self) -> None:
        res = await self.client.post(
            "/v1/auth/register", json={"email": f"{uuid4()}@example.com", "password": "Passw0rd!"}
        )
        assert res.status_code == 201, res.text
        self.headers = {"Authorization": f"Bearer {res.json()['access_token']}"}

    async def request(self, method: str, path: str, status: int = 200, **kwargs):
        res = await self.client.request(method, f"/v1{path}", headers=self.headers, **kwargs)
        assert res.status_code == status, res.text
        return res.json()

    async def set_rule(self, exercise: str, status: int = 200, **config):
        return await self.request("PUT", f"/progression/{exercise}/rule", status, json=config)

    async def log_sessions(self, exercise: str, weight: float, reps: int, rpe: float, count: int = 3):
        block = await self.request("GET", "/workouts/active-block")
        for days_ago in range(count, 0, -1):
            await self.request("POST", "/workouts/sessions", 201, json={
                "training_block_id": block["id"],
                "date": (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(),
                "exercises": [{
                    "exercise_id": exercise,
                    "order_index": 0,
                    "sets": [{"set_number": n, "weight": weight, "reps": reps, "rpe": rpe} for n in (1, 2, 3)],
                }],
            })


@pytest.fixture
async def api():
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.connect() as conn:
        transaction = await conn.begin()
        await conn.run_sync(Base.metadata.create_all)

        def new_session() -> AsyncSession:
            # commit() inside the app only releases a savepoint, never the outer transaction
            return AsyncSession(conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

        async def override_get_db():
            async with new_session() as session:
                yield session
                await session.commit()

        async with new_session() as session:
            group = MuscleGroup(name=f"group {uuid4()}")
            squat = Exercise(canonical_name=f"squat {uuid4()}", muscle_group=group)
            curl = Exercise(canonical_name=f"curl {uuid4()}", muscle_group=group)
            session.add_all([group, squat, curl])
            await session.commit()

        generator = AsyncMock()
        generator.generate_explanation.return_value = "stub explanation"
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_explanation_generator] = lambda: generator
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                api = Api(client, str(squat.id), str(curl.id))
                await api.login_new_user()
                yield api
        finally:
            app.dependency_overrides.clear()
            await transaction.rollback()
    await engine.dispose()


async def test_defaults_to_linear_and_lists_every_rule(api):
    settings = await api.request("GET", f"/progression/{api.squat}/rule")
    assert settings["config"] == {"rule_name": "linear"}
    assert set(settings["defaults"]) == {"linear", "double_progression", "rpe_based", "step_loading"}
    assert settings["defaults"]["step_loading"]["hold_sessions"] == 3


@pytest.mark.parametrize("rule_name, expected_trigger", [
    ("linear", "all_sets_completed"),
    ("double_progression", "within_rep_range"),
    ("rpe_based", "rpe_below_target"),
    ("step_loading", "hold_period_complete"),
])
async def test_chosen_rule_drives_the_recommendation(api, rule_name, expected_trigger):
    await api.log_sessions(api.squat, weight=200, reps=8, rpe=6.5)
    await api.set_rule(api.squat, rule_name=rule_name)
    rec = await api.request("GET", f"/progression/{api.squat}")
    assert rec["rule_name"] == rule_name
    assert rec["trigger_condition"] == expected_trigger


async def test_custom_settings_reach_the_rule(api):
    await api.log_sessions(api.squat, weight=200, reps=8, rpe=6.5)
    await api.set_rule(api.squat, rule_name="step_loading", hold_sessions=5)
    rec = await api.request("GET", f"/progression/{api.squat}")
    assert rec["trigger_condition"] == "within_hold_period"


async def test_only_provided_settings_are_stored(api):
    await api.set_rule(api.squat, rule_name="rpe_based", target_rpe=7, backoff_reps=None)
    settings = await api.request("GET", f"/progression/{api.squat}/rule")
    assert settings["config"] == {"rule_name": "rpe_based", "target_rpe": 7}


async def test_each_exercise_keeps_its_own_rule(api):
    await api.set_rule(api.squat, rule_name="rpe_based")
    await api.set_rule(api.curl, rule_name="double_progression")
    assert (await api.request("GET", f"/progression/{api.squat}/rule"))["config"]["rule_name"] == "rpe_based"
    assert (await api.request("GET", f"/progression/{api.curl}/rule"))["config"]["rule_name"] == "double_progression"


async def test_rules_are_private_to_each_user(api):
    await api.set_rule(api.squat, rule_name="rpe_based")
    await api.login_new_user()
    settings = await api.request("GET", f"/progression/{api.squat}/rule")
    assert settings["config"] == {"rule_name": "linear"}


async def test_saving_a_rule_keeps_the_profile(api):
    await api.request("PUT", "/users/profile", json={"age": 45})
    await api.set_rule(api.squat, rule_name="step_loading")
    assert (await api.request("GET", "/users/profile"))["age"] == 45


async def test_profile_adjustments_are_reported(api):
    await api.request("PUT", "/users/profile", json={"primary_goal": "strength"})
    settings = await api.set_rule(api.squat, rule_name="double_progression")
    assert settings["profile_adjustments"] == {"min_reps": 3, "max_reps": 5}
    settings = await api.set_rule(api.squat, rule_name="double_progression", min_reps=6, max_reps=10)
    assert settings["profile_adjustments"] == {}


@pytest.mark.parametrize("config", [
    {"rule_name": "nonexistent"},
    {"weight_increment": 5},                                               # no rule_name
    {"rule_name": "linear", "hold_sessions": 3},                           # another rule's setting
    {"rule_name": "linear", "weight_increment": -5},
    {"rule_name": "double_progression", "min_reps": 12, "max_reps": 8},
    {"rule_name": "double_progression", "min_reps": 15},                   # above the default max
])
async def test_invalid_config_is_rejected_and_not_saved(api, config):
    await api.set_rule(api.squat, status=422, **config)
    settings = await api.request("GET", f"/progression/{api.squat}/rule")
    assert settings["config"] == {"rule_name": "linear"}


async def test_unknown_exercise_returns_404(api):
    await api.request("GET", f"/progression/{uuid4()}/rule", 404)
    await api.set_rule(str(uuid4()), status=404, rule_name="linear")


async def test_login_is_required(api):
    api.headers = {}
    res = await api.client.get(f"/v1/progression/{api.squat}/rule")
    assert res.status_code in (401, 403)
