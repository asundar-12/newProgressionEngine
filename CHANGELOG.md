# CHANGELOG

All notable changes to the Explainable Training Intelligence Engine are recorded here.

Format per entry:

```
### [type] Short description
- File(s) changed
- What changed and why
```

Types: `feat` · `fix` · `refactor` · `schema` · `test` · `docs` · `config`

---

## Phase 1 — Foundation: Auth, Database Schema, Core Config
> Requirements covered: 1 (User Auth), 2 (Data Model), 22 (Security), 25 (Initial Seeding)
>
> Goal: Establish the database hierarchy, authentication plumbing, and project config so all future phases build on a stable base.

### [schema] Define User ORM model with soft delete and relationships
- `backend/app/models/user.py`
- Added `User` SQLAlchemy model with UUID PK, unique indexed email, bcrypt password hash, timezone-aware timestamps, and `deleted` soft-delete flag. Relationships declared to `Program`, `Session`, and `UserPreferences`.

### [schema] Define workout hierarchy ORM models
- `backend/app/models/workout.py`
- Added `MuscleGroup`, `Exercise`, `ExerciseAlias`, `Program`, `TrainingBlock`, `Session`, `ExerciseEntry`, `Set`. Implements the full `User → Program → TrainingBlock → Session → ExerciseEntry → Set` hierarchy. `Session.metadata_` and `Set.metadata_` use JSONB. `Session.user_id` denormalized with index for time-series queries. Sets ordered by `set_number` at ORM level.

### [schema] Define UserPreferences ORM model
- `backend/app/models/preferences.py`
- Added `UserPreferences` with one-to-one FK to `User` (enforced by `unique=True`). `rule_configurations` stored as JSONB mapping exercise UUID → `{rule_name, parameters}`. Supports `experience_level` and `unit_system` fields.

### [config] Project configuration and environment setup
- `backend/app/core/config.py`
- Added Pydantic settings class loading database URL, JWT secret, Claude API key, and environment from environment variables.

---

## Phase 2 — Workout Logging: API, Schemas, Validation
> Requirements covered: 3 (Workout Logging Interface), 14 (RESTful API), 19 (Exercise Aliases), 20 (Program & Block Structure)
>
> Goal: Users can log sessions through the API. All input is validated. Data is persisted transactionally.

### [feat] Add workout Pydantic schemas
- `backend/app/schemas/workout.py`
- Added `SetCreate`, `SetResponse`, `ExerciseEntryCreate`, `ExerciseEntryResponse`, `SessionCreate`, `SessionResponse`, `SessionListResponse`, `ExerciseResponse`. `SessionCreate` includes `date_not_in_future` validator. `SessionListResponse` provides lightweight list shape without loading all nested sets.

### [feat] Workout service layer
- `backend/app/services/workout_service.py`
- Added `create_session`, `get_session_by_id`, `list_sessions`, `list_exercises`. All DB interaction lives here, separated from route handlers. `create_session` flushes after each parent record (Session, then ExerciseEntry) to obtain PKs before writing FK-dependent children. `list_exercises` joins aliases for search filtering while using `selectinload` for alias data loading independently.

### [feat] POST /v1/workouts/sessions endpoint
- `backend/app/api/v1/endpoints/workouts.py`
- Creates `Session → ExerciseEntry[] → Set[]` in one transaction. Re-fetches with `selectinload` after flush so the response includes fully nested entries and sets.

### [feat] GET /v1/workouts/sessions endpoint
- `backend/app/api/v1/endpoints/workouts.py`
- Paginated session list (skip/limit). `exercise_count` computed from `len(session.exercise_entries)` — entries loaded via `selectinload` without sets for efficiency.

### [feat] GET /v1/workouts/sessions/{session_id} endpoint
- `backend/app/api/v1/endpoints/workouts.py`
- Fetches a single session with all exercise entries and sets. Returns 404 if not found or not owned by the requesting user.

### [feat] GET /v1/workouts/exercises endpoint
- `backend/app/api/v1/endpoints/workouts.py`
- Returns exercise list with muscle group name and aliases. Supports `?search=` query param for alias-aware case-insensitive filtering. `muscle_group` and `aliases` mapped explicitly from ORM relationships to match the `str` / `list[str]` schema types.

### [feat] Register workouts router in main.py
- `backend/app/main.py`
- Imported and registered `workouts.router` under `/v1/workouts`. All four workout endpoints are now live at app startup.

### Known limitations in this phase
- `user_id` is passed as a query parameter — JWT auth is Phase 4
- Soft-deleted `ExerciseEntry`/`Set` records are not filtered when loaded via `selectinload`; filtered at the `Session` level only
- No validation that `training_block_id` or `exercise_id` belong to the requesting user beyond FK constraint errors

---

## Phase 3 — Progression Engine: Rules, Statistics, Recommendations
> Requirements covered: 4 (Linear Progression), 5 (Double Progression), 6 (RPE-Based), 7 (Step Loading), 8 (Statistical Analysis), 9 (Recommendation Structure), 17 (Unit Tests), 21 (Config Parser)
>
> Goal: Deterministic, testable progression logic. Rules produce `Recommendation` objects with full structured reasoning. Statistical layer identifies trends.

### [feat] Add progression Pydantic schemas
- `backend/app/schemas/progression.py`
- Added `EvidencePoint`, `Recommendation`, `TrendResponse`, `ProgressionOverrideRequest`. Added four rule config schemas: `LinearProgressionConfig`, `DoubleProgressionConfig` (with `max_reps > min_reps` validation), `RPEBasedConfig`, `StepLoadingConfig`. `rule_name` constrained to Literal union across all four rule types.

### [feat] Implement LinearProgressionRule
- `backend/app/services/progression/linear.py`
- Evaluates last N sessions, checks all sets/reps completed against `required_sets` × `required_reps`. Handles two consecutive failures (hold weight). Outputs `Recommendation` with trigger condition and evidence points from last 3 sessions.

### [feat] Implement DoubleProgressionRule
- `backend/app/services/progression/double_progression.py`
- Tracks position within a `min_reps`–`max_reps` range. Increases weight when all sets hit `max_reps`; reduces weight on two consecutive sessions below `min_reps`. Raises `ValueError` on invalid config (`max_reps <= min_reps`).

### [feat] Implement RPEBasedRule
- `backend/app/services/progression/rpe_based.py`
- Averages RPE over `session_window` sessions, computes drift against `target_rpe`. Increases weight if drift ≤ −1.0; holds if drift ≥ +1.0; holds at 0.85 confidence if within ±1.0. Returns `missing_rpe_data` if any session in window lacks RPE. Confidence scales dynamically with drift magnitude.

### [feat] Implement StepLoadingRule
- `backend/app/services/progression/step_loading.py`
- Counts consecutive sessions at current weight (walking backwards through history). Increases weight after `hold_sessions` threshold. Counter resets whenever weight changes.

### [feat] Implement StatisticalAnalyzer
- `backend/app/services/progression/statistics.py`
- Linear regression (scipy) over last 6 sessions for weight, volume, and estimated 1RM (Epley formula). Classifies as progressing / regressing (p < 0.05) or stalling. Also provides `detect_stall` and `compute_fatigue_indicators` (RPE drift + volume trend).

### [feat] Implement ProgressionEngine
- `backend/app/services/progression/engine.py`
- Orchestrates rule selection from `RULE_REGISTRY` using `rule_config` dict. Forwards parameters to rule constructor. Enriches `structured_reasoning.extra["trend"]` with estimated 1RM trend when ≥ 3 sessions available. Raises `ValueError` for unknown rule names.

### [fix] Remove dead code in LinearProgressionRule._completed_prescribed
- `backend/app/services/progression/linear.py`
- Removed unused `qualifying_sets` list comprehension. The `not session.sets[0]` condition was always `False` (dataclasses are truthy), making the variable dead code. The correct `completed` count was already computed independently.

### [test] Unit tests for all four progression rules and ProgressionEngine
- `backend/tests/unit/test_progression_rules.py`
- `backend/tests/unit/test_engine.py`
- Deterministic inputs → expected outputs. Covers: all trigger conditions per rule, consecutive failure/success sequences, RPE boundary values (exactly ±1.0 and just inside threshold), stall detection with insufficient data, `compute_fatigue_indicators`, trend enrichment present/absent based on history length, unknown rule error, parameter forwarding, available rules list.

### [config] Add conftest.py for pytest import resolution
- `backend/conftest.py`
- Inserts `backend/` onto `sys.path` so `app.*` imports resolve correctly when pytest runs from the `backend/` directory.

---

## Phase 4 — Explanation Layer: Claude Integration, Fallback, Caching
> Requirements covered: 10 (Natural Language Explanation), 18 (Graceful Degradation)
>
> Goal: `structured_reasoning` from the engine is transformed into a coaching-style explanation. System remains fully functional when Claude API is unavailable.

### [feat] Implement ClaudeExplanationGenerator with cache and circuit breaker
- `backend/app/services/explanation/claude_generator.py`
- Calls Claude API (`claude_model` from settings) with `structured_reasoning` dict and a fixed coaching system prompt. Returns 2–3 sentence explanation. On any failure, calls `format_fallback()` which renders structured reasoning as labeled plain text — system remains functional.
- `ExplanationCache`: in-memory dict keyed on SHA-256 hash of JSON-serialised reasoning. 24-hour TTL (configurable via `explanation_cache_ttl_seconds`). Prevents redundant API calls for identical reasoning.
- `CircuitBreaker`: trips to OPEN after 5 consecutive failures. Transitions to HALF_OPEN after 60 seconds, CLOSED on first success. `is_degraded` property exposed for frontend degraded-mode indicator.

### [feat] Add get_exercise_history and get_rule_config to workout service
- `backend/app/services/workout_service.py`
- `get_exercise_history`: queries sessions for a user/exercise pair ordered oldest→newest, converts ORM rows to `SessionData` / `SetData` objects ready for the progression engine.
- `get_rule_config`: reads `UserPreferences.rule_configurations` JSONB for the exercise-specific rule config. Defaults to `{"rule_name": "linear"}` if no preferences exist.

### [feat] Create progression_service.py
- `backend/app/services/progression_service.py`
- Orchestrates the full recommendation pipeline: load history → load rule config → run `ProgressionEngine` → generate Claude explanation → convert dataclass `Recommendation` to Pydantic `RecommendationSchema`.
- `_to_schema`: maps engine dataclass fields to API schema, including flattening `trigger_condition` and `evidence_data_points` from `StructuredReasoning`.
- `_coerce_to_json_safe`: recursively converts UUID and datetime values to strings for Claude serialisation.

### [feat] GET /v1/progression/{exercise_id} endpoint
- `backend/app/api/v1/endpoints/progression.py`
- Main recommendation entry point. `get_explanation_generator()` is an `lru_cache` singleton so the in-memory cache and circuit breaker persist across requests. `user_id` passed as query param (temporary — will be replaced by JWT in Phase 6).

### [feat] POST /v1/explanations/generate endpoint
- `backend/app/api/v1/endpoints/explanations.py`
- On-demand explanation regeneration from a `structured_reasoning` payload. Returns `is_fallback: true` when circuit breaker is open, allowing the frontend to display a degraded-mode indicator.

### [feat] Register progression and explanations routers in main.py
- `backend/app/main.py`
- Added `/v1/progression` and `/v1/explanations` routers.

---

## Phase 5 — Frontend: Logging UI, Recommendation Display, Charts
> Requirements covered: 3 (Logging Interface), 11 (Recommendation Display), 12 (Per-Exercise Charts), 13 (Session & Block Summary), 16 (Mobile Responsiveness)
>
> Goal: Users can log workouts, see recommendations with explanations, and visualize progress — on mobile and desktop.
>
> Stack: Vite + React + TypeScript + Tailwind CSS + Recharts (replaced Next.js — FastAPI provides all backend API routes, SSR not needed)

### [config] Scaffold Vite + React + TypeScript frontend
- `frontend/` (via `npx create-vite@latest --template react-ts`)
- `frontend/vite.config.ts` — added `@tailwindcss/vite` plugin and `/v1` proxy to `http://localhost:8000`
- `frontend/src/index.css` — replaced Vite boilerplate with `@import "tailwindcss"` entry point

### [feat] TypeScript types matching backend schemas
- `frontend/src/types/index.ts`
- Interfaces for all backend response/create shapes: `SetResponse`, `ExerciseEntryResponse`, `SessionResponse`, `SessionListResponse`, `ExerciseResponse`, `ExerciseHistoryPoint`, `SetCreate`, `ExerciseEntryCreate`, `SessionCreate`, `EvidencePoint`, `Recommendation`, `GenerateExplanationResponse`.

### [feat] API client
- `frontend/src/api/client.ts`
- Axios instance with `baseURL: '/v1'` (proxied to FastAPI). Functions: `createSession`, `getSessions`, `getSession`, `getExercises`, `getExerciseHistory`, `getRecommendation`, `generateExplanation`.

### [feat] WorkoutLogger component
- `frontend/src/components/WorkoutLogger.tsx`
- Exercise search (alias-aware via `?search=` query param), multi-exercise session builder, per-exercise set rows (weight / reps / RPE), add/remove sets, session notes, client-side validation, POST to `/v1/workouts/sessions`. Mobile-first Tailwind layout.

### [feat] RecommendationCard component
- `frontend/src/components/RecommendationCard.tsx`
- Displays `recommendation_text` and `natural_language_explanation`. Confidence badge (colour-coded). Expandable panel for evidence table and raw `structured_reasoning` JSON. Accept and Override actions — override requires a non-empty reason string.

### [feat] ProgressChart component
- `frontend/src/components/ProgressChart.tsx`
- Recharts `LineChart` inside `ResponsiveContainer`. Three metric tabs: Max Weight, Volume, Estimated 1RM. Auto-fetches from `GET /v1/workouts/exercises/{id}/history`. Loading / empty / error states handled.

### [feat] SessionSummary component
- `frontend/src/components/SessionSummary.tsx`
- Per-session totals: sets, reps, total volume, best estimated 1RM (Epley). RPE heatmap — one coloured cell per set (green ≤6 / yellow 7–8 / red ≥9). Session notes display.

### [feat] BlockOverview component
- `frontend/src/components/BlockOverview.tsx`
- Block-level stats: session count, total exercises, avg exercises/session. Weekly frequency bar chart rendered with inline `style={{ height }}` (dynamic values not possible via Tailwind classes).

### [feat] App.tsx — four-tab SPA shell
- `frontend/src/App.tsx`
- Sticky top nav with four tabs: Log Workout, Progress, Recommendation, History. Shared exercise picker dropdown reused in Progress and Recommendation tabs. Session expand/collapse in History tab. Temporary hard-coded `DEMO_USER_ID` / `DEMO_BLOCK_ID` constants (will be replaced by JWT auth in Phase 6).

### [feat] GET /v1/workouts/exercises/{exercise_id}/history endpoint
- `backend/app/schemas/workout.py` — added `ExerciseHistoryPoint` schema
- `backend/app/services/workout_service.py` — added `get_exercise_chart_data` (per-session aggregates: max weight, total volume, best Epley 1RM; optional `start_date`/`end_date` filtering)
- `backend/app/api/v1/endpoints/workouts.py` — added `GET /exercises/{exercise_id}/history` route

---

## Phase 6 — Authentication, User Intelligence, Performance, Hardening
> Requirements covered: 22 (Security/JWT), 15 (Data Export), 23 (Performance & Scalability), 24 (Error Handling & Logging)
>
> Goal: Real user identity via JWT, profile-driven training recommendations, indexed queries, and observable production behaviour.

---

### Phase 6.1 — JWT Authentication
> Dependency: All Phase 6.2+ features require authenticated user identity.

#### [feat] JWT authentication middleware and token endpoints
- `backend/app/core/security.py` — token creation/verification (HS256), password hashing with bcrypt
- `backend/app/schemas/auth.py` — `LoginRequest`, `RegisterRequest`, `TokenResponse`
- `backend/app/services/user_service.py` — `register_user`, `authenticate_user`
- `backend/app/api/v1/endpoints/auth.py` — `POST /v1/auth/register`, `POST /v1/auth/login`
- `backend/app/api/v1/dependencies.py` — `get_current_user()` FastAPI dependency: extracts and validates Bearer token, returns authenticated `User` ORM object
- All existing endpoints: replaced `user_id: UUID = Query(...)` with `current_user: User = Depends(get_current_user)`
- `frontend/src/api/client.ts` — Bearer token attached to every request; `localStorage` token storage with `getToken`/`setToken`/`clearToken`
- `frontend/src/components/AuthForm.tsx` — login/register form with error handling
- `frontend/src/App.tsx` — auth gate renders `AuthForm` when unauthenticated; logout clears token

#### [feat] GET /v1/workouts/active-block — resolve training block without hardcoded ID
- `backend/app/services/workout_service.py` — `get_or_create_default_block`: returns user's most recent block; auto-creates "General Training" program + "Default Block" if none exist
- `backend/app/api/v1/endpoints/workouts.py` — `GET /v1/workouts/active-block` returns `{id, name}`
- `frontend/src/api/client.ts` — `getActiveBlock()` function
- `frontend/src/App.tsx` — fetches block ID on login; passes it to `WorkoutLogger`; removes `DEMO_BLOCK_ID` constant

---

### Phase 6.2 — User Profile + ProfileAdjuster
> Dependency: Phase 6.1 (JWT) must be complete.
>
> Goal: Store biographical and training context per user. Modulate rule parameters before engine dispatch without touching rule implementations.

#### [schema] Add profile columns to user_preferences table
- `backend/app/models/preferences.py` — five nullable columns added: `age`, `sex`, `body_weight_kg`, `training_frequency_per_week`, `primary_goal`
- `backend/alembic/versions/3ec76309e300_add_user_profile_columns.py` — migration with five `op.add_column()` calls, all `nullable=True`

#### [feat] UserProfile Pydantic schemas
- `backend/app/schemas/preferences.py` — `UserProfileRead` and `UserProfileUpdate` covering all five profile fields plus `experience_level` and `unit_system`

#### [feat] GET/PUT /v1/users/profile endpoints
- `backend/app/api/v1/endpoints/users.py` — `GET /v1/users/profile` returns current user's profile (creates default row if absent); `PUT /v1/users/profile` applies partial update; both use `Depends(get_current_user)`

#### [feat] UserProfile dataclass in progression base
- `backend/app/services/progression/base.py` — `UserProfile` dataclass with all five profile fields as `Optional`, colocated with `SessionData` and `SetData`

#### [feat] ProfileAdjuster class
- `backend/app/services/progression/profile_adjuster.py` — stateless class with `adjust(rule_config: dict, profile: UserProfile) -> dict`
- Adjustments applied in order: goal → age → frequency → experience_level. Returns a copy; never mutates input.

#### [feat] get_user_profile() in workout service
- `backend/app/services/workout_service.py` — `get_user_profile(db, user_id) -> UserProfile`; maps ORM row to dataclass; returns default profile if no preferences row exists

#### [feat] ProgressionEngine accepts optional UserProfile
- `backend/app/services/progression/engine.py` — `get_recommendation` accepts `user_profile: Optional[UserProfile] = None`; calls `ProfileAdjuster().adjust()` before rule dispatch; backward-compatible

#### [feat] progression_service.py fetches and passes UserProfile
- `backend/app/services/progression_service.py` — calls `get_user_profile()` then passes profile to engine

#### [feat] ProfileForm component and Profile tab
- `frontend/src/components/ProfileForm.tsx` — controlled inputs for age, sex, body weight (unit-aware), training frequency (1–7), primary goal (radio); calls `PUT /v1/users/profile`
- `frontend/src/App.tsx` — `'profile'` tab added; renders `<ProfileForm />` when active

---

### Phase 6.3 — Production Hardening: Export, Logging, Health
> Dependency: Phase 6.1 (export must use authenticated user identity)

#### [feat] GET /v1/users/export endpoint
- `backend/app/services/workout_service.py` — `export_user_data(db, user_id)`: loads all sessions (including soft-deleted) with entries and sets; returns hierarchical dict
- `backend/app/api/v1/endpoints/users.py` — `GET /v1/users/export?format=json|csv`; JSON returns hierarchical attachment; CSV streams flattened one-row-per-set via `StreamingResponse`

#### [config] Structured logging setup
- `backend/app/core/logging.py` — NEW file; `configure_logging()` uses `dictConfig` to set level from `settings.log_level`; `app.services.explanation` logger always at DEBUG to capture all Claude API request/response details separately
- `backend/app/core/config.py` — added `log_level: str = "INFO"` setting
- `backend/app/main.py` — calls `configure_logging()` at startup
- `backend/app/services/explanation/claude_generator.py` — added structured `DEBUG` log lines for every Claude API request and response (rule, trigger, tokens used)

#### [feat] Enhanced health check endpoint
- `backend/app/main.py` — `GET /health` now checks DB via `SELECT 1` and reads circuit breaker state from the singleton `ClaudeExplanationGenerator`; returns `{status, checks: {database, claude_api}}`

---

## Phase 8 — Photo-Based Workout Logging + Offline PWA Sync
> Goal: Let users snap a photo of a workout log instead of typing it in, with offline-first support for gyms with poor connectivity.

---

### Phase 8.1 — Photo Parsing Endpoint
> Dependency: Phase 6.1 (JWT) for authenticated `user_id`.

#### [refactor] Extract CircuitBreaker into a shared module
- `backend/app/services/claude_common.py` — NEW file; `CircuitBreaker`/`CircuitState`/`FAILURE_THRESHOLD`/`RECOVERY_TIMEOUT_SECONDS` moved out of `claude_generator.py` so a second Claude-calling service (`photo_parser.py`) doesn't duplicate the breaker logic
- `backend/app/services/explanation/claude_generator.py` — imports `CircuitBreaker` from `claude_common` instead of defining it locally; behavior unchanged

#### [feat] PhotoParseDraft schemas
- `backend/app/schemas/photo_parse.py` — NEW file; `DraftSetParse`, `DraftExerciseParse`, `PhotoParseDraft`, `PhotoParseResponse`. Deliberately separate from `SessionCreate` — carries per-set/per-exercise confidence and warnings so an uncertain vision extraction can be surfaced for user review before it becomes a trusted session.

#### [feat] PhotoParser service
- `backend/app/services/photo_parser.py` — NEW file; `PhotoParser.parse_photo()` calls Claude vision (`claude_vision_model`, defaults to Haiku) with a base64-encoded image, parses strict JSON output into a `PhotoParseDraft`. Never raises — falls back to an empty `degraded=True` draft on API failure, malformed JSON, or an open circuit breaker (shared `CircuitBreaker` from `claude_common.py`). `_resolve_exercise()` fuzzy-matches extracted exercise text against `Exercise.canonical_name`/`ExerciseAlias.alias_name` using stdlib `difflib` (threshold 0.6); no match leaves `matched_exercise_id=None` with a warning for manual selection.

#### [feat] POST /v1/workouts/sessions/photo endpoint
- `backend/app/api/v1/endpoints/workouts.py` — new route, JWT-protected via existing `get_current_user`. Validates content-type (`image/jpeg|png|webp`) and size (`photo_max_bytes`, default 8MB) before calling the parser. Returns a `PhotoParseDraft` for user confirmation — **never writes to `Session`/`ExerciseEntry`/`Set`**. `get_photo_parser()` is an `lru_cache` singleton mirroring `get_explanation_generator()` so circuit breaker state persists across requests.

#### [config] Vision model and photo size settings
- `backend/app/core/config.py` — added `claude_vision_model` (separate from `claude_model` — allows cheaper Haiku tier for extraction, distinct from the Sonnet tier used for explanations) and `photo_max_bytes`

#### [test] Unit tests for PhotoParser
- `backend/tests/unit/test_photo_parser.py` — mocked Anthropic client throughout, no real API calls. Covers valid parse, malformed JSON fallback, API exception fallback, circuit breaker opening after 5 failures and skipping the API call while open, image message construction (base64 + media_type), and exercise fuzzy-matching (exact, alias, below-threshold).

---

## Phase 3 Corrections — Progression Rule Fixes
> Requirements covered: 4 (Linear), 5 (Double Progression), 6 (RPE-Based), 7 (Step Loading)
>
> Goal: Bring rule behaviour in line with `requirements.MD`, including the rewritten Requirement 6. Linear progression already matched Requirement 4 and is unchanged (3×5 default).

### [feat] Prescribed-work check with top sets and back-off sets
- `backend/app/services/progression/base.py`
- Added `ProgressionRule._missed_work`, shared by RPE-based and step loading. Defaults to one top set, but every working or back-off set logged must reach its reps. Warm-ups (lighter sets before the first top set) are ignored. `required_sets`, `required_reps`, `backoff_sets`, and `backoff_reps` are configurable per exercise.

### [fix] StepLoadingRule only counts successful sessions
- `backend/app/services/progression/step_loading.py`
- Previously any three sessions at the same weight triggered an increase, even with missed reps. A session with missed work now restarts the count. New trigger `hold_period_extended`; `extra` gains `sessions_at_weight` and the prescribed-work settings.

### [feat] RPEBasedRule scales increases and reduces by percentage
- `backend/app/services/progression/rpe_based.py`
- Increase = points below target × `weight_increment`, limited to the lesser of 2 × `weight_increment` and 5% of the current weight, rounded down to `equipment_increment` (default 5). Holds with trigger `no_increment_fits` when nothing fits. Previously always a fixed `weight_increment`.
- Reduces by 5% when average RPE is ≥1.5 above target over at least two sessions (new trigger `rpe_far_above_target`). Previously never reduced.
- Missed prescribed work blocks an increase (trigger `incomplete_sets`, detail in `extra["missed_work"]`). It does not block a reduction.
- All thresholds, limits, and percentages are constructor parameters, and the values used are recorded in `extra`.

### [fix] RPEBasedRule data handling
- `backend/app/services/progression/rpe_based.py`
- Session RPE is averaged over working sets only, so easy warm-ups cannot trigger an increase.
- RPE missing on any set in the window returns `missing_rpe_data`; previously only a session with no RPE at all did.
- Weight changes only if the latest session is also past `drift_threshold`, so sessions at a previous weight cannot force a second change (new trigger `rpe_below_target_not_confirmed`).

### [fix] Weight reductions never reach zero or below
- `backend/app/services/progression/base.py`, `backend/app/services/progression/double_progression.py`
- Added `ProgressionRule._reduce_weight`, shared by double progression and RPE-based. Holds the current weight when a reduction would reach zero.

### [feat] Rule configuration types
- `backend/app/schemas/progression.py`, `frontend/src/types/index.ts`
- Extended `RPEBasedConfig` and `StepLoadingConfig` with the new settings. Added matching TypeScript interfaces and a `RuleConfiguration` union.

### [test] Cover corrected rule behaviour
- `backend/tests/unit/test_progression_rules.py`, `docs/rule_test_cases.txt`
- The test expecting a hold at RPE 9.5 now expects a reduction. Added cases for each change above, plus a check that schema defaults match rule defaults.

---

## Per-Exercise Rule Selection
> Goal: Let users choose any of the four rules for each exercise. Previously nothing could write `rule_configurations`, so every exercise used linear progression.

### [feat] Rule settings endpoints
- `backend/app/api/v1/endpoints/progression.py`, `backend/app/services/progression_service.py`, `backend/app/services/workout_service.py`, `backend/app/schemas/progression.py`
- Added `GET` and `PUT /v1/progression/{exercise_id}/rule`. Only the settings the user provides are stored. Unknown rules and settings are rejected. No migration needed.

### [fix] A chosen rep range takes priority over the primary goal
- `backend/app/services/progression/profile_adjuster.py`
- The goal's rep range is now applied only when the exercise has no `min_reps` or `max_reps` set. Previously it replaced the user's choice.

### [feat] Rule settings form
- `frontend/src/components/RuleSettingsForm.tsx`, `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/src/types/index.ts`
- The Recommendation tab shows the exercise's rule, lets the user change it, and reloads the recommendation after a save. Settings changed by the user's profile are listed.

### [test] Rule settings API
- `backend/tests/integration/test_rule_settings_api.py`, `backend/tests/unit/test_profile_adjuster.py`, `backend/tests/unit/test_engine_with_profile.py`
- The integration tests need Postgres and are skipped unless `TEST_DATABASE_URL` is set. Run from `backend/`: `TEST_DATABASE_URL=postgresql+asyncpg://user@localhost/test_db pytest`

---

## Plain-Language Explanations
> Goal: Explain recommendations in simple, full sentences, with or without Claude.

### [feat] Simpler Claude prompt and fallback text
- `backend/app/services/explanation/claude_generator.py`
- The prompt now asks for short, complete sentences in everyday words, with no jargon or field names. The fallback says what to do and why instead of listing `Rule: … Trigger: …`.

### [fix] Clearer step loading headlines
- `backend/app/services/progression/step_loading.py`
- Replaced "session(s) remaining in hold period" and "Hold period extended" with the number of successful sessions still needed. Rule decisions are unchanged.

### [test] Explanation layer
- `backend/tests/unit/test_explanation.py`
- Covers the fallback wording, missing data, caching, and Claude failures, and checks that every rule trigger has a fallback reason.

---

## Architectural Decisions

### Decision: Denormalize user_id on Session
- Date: 2026-03-08
- Status: Accepted
- Context: Time-series queries like "all squat sessions for user X" would require joining Session → TrainingBlock → Program → User without denormalization.
- Decision: Add `user_id` FK directly on `Session` with an index.
- Consequences: Enables efficient `(user_id, exercise_id, date)` queries. Adds a redundant FK that must be kept consistent on session creation.

### Decision: Claude API used only for explanation, not reasoning
- Date: 2026-03-08
- Status: Accepted
- Context: Tying progression decisions to an external API would make rules non-deterministic and untestable.
- Decision: Progression engine produces `structured_reasoning` deterministically. Claude translates it to natural language only.
- Consequences: System is always functional without Claude. Rules are unit-testable. Explanations can vary in wording but never change the underlying recommendation.

### Decision: JWT before User Profile
Date: 2026-04-07
Status: Accepted

### Context
User Profile stores training context (age, goal, frequency) that the ProfileAdjuster uses to modulate rule parameters. These adjustments are only valid when `user_id` is a verified identity claim. Storing and applying profile data against an unauthenticated `user_id` query parameter would allow any caller to apply any user's profile to any other user's recommendations.

### Decision
Phase 6.1 (JWT auth) must be fully implemented before Phase 6.2 (User Profile + ProfileAdjuster) ships API endpoints. The ProfileAdjuster and schema changes can be designed and unit-tested in isolation before JWT lands.

### Consequences
Blocks profile API endpoints until JWT is done. Profile logic itself is independently testable. No profile data is exposed in production until user identity is verified.

---

### Decision: ProfileAdjuster as standalone transformer
Date: 2026-04-07
Status: Accepted

### Context
Profile factors (age, goal, frequency) need to influence rule parameters. Options: (1) add profile awareness inside each of the 4 rule classes; (2) create a pre-processing step that adjusts `rule_config` before engine dispatch.

### Decision
Option (2): `ProfileAdjuster.adjust(rule_config, user_profile) -> dict` runs in `progression_service.py` before the engine receives the config. Rules remain pure parameter consumers with no knowledge of user profiles.

### Consequences
Rules stay independently unit-testable. Profile logic is isolated in one class with its own test suite. Adding new profile factors never touches rule implementations. The adjusted `rule_config` is computed per-request and not stored — acceptable given the <200ms p95 target.

---

### Decision: JSONB for rule_configurations in UserPreferences
- Date: 2026-03-08
- Status: Accepted
- Context: Each exercise can have a different rule with different parameters. A normalized table would require schema changes for every new rule parameter.
- Decision: Store as `{exercise_id: {rule_name, parameters}}` JSONB.
- Consequences: No migrations needed for new rule parameters. Loss of column-level DB constraints on rule parameter values — enforced by Pydantic schemas instead.

---

### Decision: Claude vision call lives outside the "explanations only" rule
Date: 2026-07-15
Status: Accepted

### Context
The existing Architectural Decision ("Claude API used only for explanation, not reasoning") states Claude only translates an already-decided, deterministic progression output into natural language — it never makes or influences a progression decision. Photo-based workout logging asks Claude to extract structured data (exercise names, weights, reps) directly from an image. That is interpretation of ambiguous visual input, not translation of an existing decision, and on its face conflicts with the existing rule.

### Decision
Photo parsing is scoped as a deliberate, isolated exception. `PhotoParser.parse_photo()` produces an unconfirmed `PhotoParseDraft` that the user must review and edit before it is submitted through the existing, unmodified `POST /v1/workouts/sessions` write path. `photo_parser.py` never writes to `Session`/`ExerciseEntry`/`Set` directly and is never called from `progression_service.py` or any rule class. Progression logic remains fully deterministic and untouched by this change. The draft's `confidence`/`match_confidence`/`overall_confidence` fields are a distinct concept from `Recommendation.confidence` (deterministic rule-output confidence) and are named separately in `photo_parse.py` to avoid conflating the two.

### Consequences
The "Claude never decides, only explains" principle holds for progression recommendations specifically. Photo parsing is a separate concern — data entry assistance, not training decision-making — and is namespaced accordingly. Bad extractions cost the user a few taps to correct; they cannot silently corrupt training history, since nothing is persisted without explicit user confirmation via the normal session-create flow.
