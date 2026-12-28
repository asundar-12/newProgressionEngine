# Entity Classes Reference

This document explains every entity class in the Explainable Training Intelligence Engine — both the SQLAlchemy ORM models (database layer) and the Pydantic schemas (API layer).

---

## Table of Contents

1. [Domain Hierarchy](#domain-hierarchy)
2. [ORM Models](#orm-models)
   - [User](#user)
   - [UserPreferences](#userpreferences)
   - [MuscleGroup](#musclegroup)
   - [Exercise](#exercise)
   - [ExerciseAlias](#exercisealias)
   - [Program](#program)
   - [TrainingBlock](#trainingblock)
   - [Session](#session)
   - [ExerciseEntry](#exerciseentry)
   - [Set](#set)
3. [Pydantic Schemas — Workout](#pydantic-schemas--workout)
   - [SetCreate](#setcreate)
   - [SetResponse](#setresponse)
   - [ExerciseEntryCreate](#exerciseentrycreate)
   - [ExerciseEntryResponse](#exerciseentryresponse)
   - [SessionCreate](#sessioncreate)
   - [SessionResponse](#sessionresponse)
   - [SessionListResponse](#sessionlistresponse)
   - [ExerciseResponse](#exerciseresponse)
4. [Pydantic Schemas — Progression](#pydantic-schemas--progression)
   - [EvidencePoint](#evidencepoint)
   - [Recommendation](#recommendation)
   - [TrendResponse](#trendresponse)
   - [ProgressionOverrideRequest](#progressionoverriderequest)
   - [LinearProgressionConfig](#linearprogressionconfig)
   - [DoubleProgressionConfig](#doubleprogressionconfig)
   - [RPEBasedConfig](#rpebasedconfig)
   - [StepLoadingConfig](#steploadingconfig)

---

## Domain Hierarchy

The core data model follows a strict ownership hierarchy:

```
User
├── UserPreferences          (one-to-one)
└── Program                  (one-to-many)
    └── TrainingBlock        (one-to-many)
        └── Session          (one-to-many)
            └── ExerciseEntry  (one-to-many, ordered)
                └── Set        (one-to-many, ordered by set_number)

MuscleGroup
└── Exercise                 (one-to-many)
    ├── ExerciseAlias        (one-to-many)
    └── ExerciseEntry        (referenced via FK, cross-cutting)
```

`Exercise` and `MuscleGroup` are **global reference data** — not owned by any user. `ExerciseEntry` is the join point where a user's session references a global exercise.

---

## ORM Models

Source files: `backend/app/models/user.py`, `backend/app/models/workout.py`, `backend/app/models/preferences.py`

All ORM models inherit from SQLAlchemy's `Base` (declarative base). All primary keys are UUID v4, generated at insert time.

---

### User

**Table:** `users`
**File:** `backend/app/models/user.py`

The root entity. Every piece of user-generated data traces back to a `User` row.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `email` | String(255) | unique, not null, indexed | Login identifier |
| `password_hash` | String(255) | not null | Bcrypt hash of the user's password |
| `created_at` | DateTime(tz) | server default now() | Account creation timestamp |
| `updated_at` | DateTime(tz) | server default now(), auto-updates | Last modification timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag — row is hidden but retained |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `programs` | `list[Program]` | one-to-many | All training programs owned by the user |
| `sessions` | `list[Session]` | one-to-many | Direct link to all sessions (bypasses the program hierarchy for efficient querying) |
| `preferences` | `UserPreferences` | one-to-one | User's rule and unit preferences |

**Design notes:**
- `email` is indexed because authentication queries always filter on it.
- `deleted=True` hides the account without permanently destroying workout history — supports account recovery.
- The direct `sessions` relationship exists alongside the nested `Program → TrainingBlock → Session` path because time-series queries (e.g., "all bench press sessions this month") need fast access without joining through programs.

---

### UserPreferences

**Table:** `user_preferences`
**File:** `backend/app/models/preferences.py`

Stores per-user settings that govern how the progression engine behaves. One row per user, created on registration.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `user_id` | UUID | FK → users.id, unique, not null | Owner — the `unique` constraint enforces the one-to-one relationship at the DB level |
| `experience_level` | String(50) | not null, default "beginner" | Contextual hint for the progression engine; values like `"beginner"`, `"intermediate"`, `"advanced"` |
| `rule_configurations` | JSONB | not null, default `{}` | Maps `exercise_id` (UUID string) → `{rule_name, parameters}`. Controls which progression rule is applied per exercise |
| `unit_system` | String(10) | not null, default "imperial" | `"imperial"` (lbs) or `"metric"` (kg) — controls weight display |
| `updated_at` | DateTime(tz) | auto-updates | Last time preferences were changed |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `user` | `User` | many-to-one | Back reference to the owning user |

**`rule_configurations` schema (JSONB):**

```json
{
  "<exercise_uuid>": {
    "rule_name": "linear",
    "parameters": {
      "weight_increment": 5.0,
      "required_sets": 3,
      "required_reps": 5
    }
  }
}
```

The JSONB structure allows adding new rule parameters without a schema migration.

---

### MuscleGroup

**Table:** `muscle_groups`
**File:** `backend/app/models/workout.py`

A simple lookup table for categorizing exercises. Examples: `"Chest"`, `"Back"`, `"Legs"`, `"Shoulders"`.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `name` | String(100) | unique, not null | Human-readable category name |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `exercises` | `list[Exercise]` | one-to-many | All exercises classified under this group |

**Design notes:**
- No `deleted` flag — muscle groups are reference data, not user-owned. They should only ever be added, not removed.

---

### Exercise

**Table:** `exercises`
**File:** `backend/app/models/workout.py`

Represents a canonical exercise definition, shared across all users. This is the stable identity used for progression tracking.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Stable identifier used in FK references and progression queries |
| `canonical_name` | String(255) | unique, not null | The official name, e.g. `"Barbell Back Squat"` |
| `muscle_group_id` | UUID | FK → muscle_groups.id, not null | Category assignment |
| `created_at` | DateTime(tz) | server default now() | When the exercise was added to the library |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `muscle_group` | `MuscleGroup` | many-to-one | The muscle group this exercise belongs to |
| `aliases` | `list[ExerciseAlias]` | one-to-many | Alternative names (e.g., `"Squat"`, `"Back Squat"`) that resolve to this exercise |
| `entries` | `list[ExerciseEntry]` | one-to-many | All instances of this exercise across all user sessions |

**Design notes:**
- `canonical_name` is used as the stable display label. User-submitted names are normalized to a canonical exercise via aliases.
- No `deleted` flag — exercises are global reference data.

---

### ExerciseAlias

**Table:** `exercise_aliases`
**File:** `backend/app/models/workout.py`

Maps alternate user-submitted names to a canonical `Exercise`. Enables fuzzy matching during workout logging.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `exercise_id` | UUID | FK → exercises.id, not null | The canonical exercise this alias resolves to |
| `alias_name` | String(255) | not null, indexed | The alternate name, e.g. `"Bench"`, `"Flat Press"` |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `exercise` | `Exercise` | many-to-one | The canonical exercise |

**Design notes:**
- `alias_name` is indexed because lookup queries search by name.
- Multiple aliases can point to the same exercise; one alias maps to exactly one exercise.

---

### Program

**Table:** `programs`
**File:** `backend/app/models/workout.py`

A top-level container for a user's training plan. A program groups related training blocks together (e.g., a 12-week strength program).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `user_id` | UUID | FK → users.id, not null | Owning user |
| `name` | String(255) | not null | Display name, e.g. `"Starting Strength"` |
| `description` | Text | nullable | Optional free-text description of the program's goals |
| `created_at` | DateTime(tz) | server default now() | Creation timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `user` | `User` | many-to-one | Owning user |
| `training_blocks` | `list[TrainingBlock]` | one-to-many | Ordered phases within the program |

---

### TrainingBlock

**Table:** `training_blocks`
**File:** `backend/app/models/workout.py`

A time-bounded phase within a program. Examples: `"Week 1-4: Accumulation"`, `"Deload Week"`. Training blocks are used to segment training history into meaningful periods for analysis.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `program_id` | UUID | FK → programs.id, not null | Owning program |
| `name` | String(255) | not null | Display name for this phase |
| `start_date` | Date | not null | When this block begins |
| `end_date` | Date | nullable | When this block ends (null = ongoing) |
| `goals` | Text | nullable | Free-text description of what this block is meant to achieve |
| `created_at` | DateTime(tz) | server default now() | Creation timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `program` | `Program` | many-to-one | Owning program |
| `sessions` | `list[Session]` | one-to-many | All training sessions within this block |

**Design notes:**
- `end_date` is nullable to support active/ongoing blocks.
- The `start_date`/`end_date` range enables filtering session history by phase.

---

### Session

**Table:** `sessions`
**File:** `backend/app/models/workout.py`

A single training session — one visit to the gym. This is the primary unit of workout logging.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `training_block_id` | UUID | FK → training_blocks.id, not null | The block this session belongs to |
| `user_id` | UUID | FK → users.id, not null, indexed | Denormalized for fast per-user queries |
| `date` | DateTime(tz) | not null, indexed | When the session occurred |
| `notes` | Text | nullable | Free-text session notes (how you felt, injury notes, etc.) |
| `metadata_` | JSONB | nullable | Flexible extensible fields — e.g., `sleep_quality`, `stress_level`, `bodyweight` |
| `created_at` | DateTime(tz) | server default now() | Record creation timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `user` | `User` | many-to-one | Owning user (denormalized from the block → program path) |
| `training_block` | `TrainingBlock` | many-to-one | Parent block |
| `exercise_entries` | `list[ExerciseEntry]` | one-to-many | The exercises performed in this session |

**Design notes:**
- `user_id` is denormalized here (it could be reached through `training_block → program → user`). The direct FK + index allows efficient time-series queries like `WHERE user_id = ? AND date > ?` without joining through the program hierarchy.
- `date` is indexed because the most common query pattern is `(user_id, exercise_id, date)`.
- `metadata_` uses JSONB so contextual factors (sleep, stress, bodyweight) can be captured without schema migrations as new fields are discovered.

---

### ExerciseEntry

**Table:** `exercise_entries`
**File:** `backend/app/models/workout.py`

Represents one exercise performed within a session. A session contains an ordered list of exercise entries. Each entry references a canonical `Exercise` and contains one or more `Set` records.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `session_id` | UUID | FK → sessions.id, not null | Parent session |
| `exercise_id` | UUID | FK → exercises.id, not null, indexed | Which exercise was performed |
| `order_index` | Integer | not null | Position in the session workout (0-based) |
| `created_at` | DateTime(tz) | server default now() | Record creation timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `session` | `Session` | many-to-one | Parent session |
| `exercise` | `Exercise` | many-to-one | The canonical exercise performed |
| `sets` | `list[Set]` | one-to-many | All sets for this entry, ordered by `set_number` |

**Design notes:**
- `exercise_id` is indexed to support the query pattern `WHERE exercise_id = ? AND user_id = ?` when pulling progression history for a specific exercise.
- `order_index` preserves the order exercises were performed in a session, which may matter for fatigue modeling in future extensions.
- Sets are eagerly ordered by `set_number` at the ORM relationship level.

---

### Set

**Table:** `sets`
**File:** `backend/app/models/workout.py`

The atomic unit of workout data. A set captures exactly what was lifted: how many reps at what weight, with optional exertion metrics.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | Unique identifier |
| `exercise_entry_id` | UUID | FK → exercise_entries.id, not null | Parent exercise entry |
| `set_number` | Integer | not null | Set sequence number within the entry (1-indexed) |
| `weight` | Float | not null | Load lifted, in the user's preferred unit (lbs or kg) |
| `reps` | Integer | not null | Repetitions completed |
| `rpe` | Float | nullable, 1–10 | Rate of Perceived Exertion. Measures how hard the set felt on a 1–10 scale. Used by the RPE-based progression rule |
| `rir` | Integer | nullable, ≥ 0 | Reps In Reserve. How many more reps could have been done before failure. Complementary to RPE |
| `metadata_` | JSONB | nullable | Extensible set-level data — e.g., tempo, band tension, pause duration |
| `created_at` | DateTime(tz) | server default now() | Record creation timestamp |
| `deleted` | Boolean | default False, not null | Soft-delete flag |

**Relationships:**

| Attribute | Type | Direction | Description |
|---|---|---|---|
| `exercise_entry` | `ExerciseEntry` | many-to-one | Parent exercise entry |

**Key computed values (not stored, derived in application layer):**

- **Estimated 1RM:** `weight × (1 + reps / 30)` — used for trend analysis
- **Volume:** `weight × reps` (per set); summed across sets for total session volume

**Design notes:**
- `rpe` and `rir` are complementary exertion metrics. RPE says how hard it was (8/10 = hard but 2 more reps were possible). RIR says how much gas was left (2 RIR = 2 reps left in the tank). Mathematically, `RIR ≈ 10 - RPE`.
- `metadata_` at the set level allows capturing advanced logging data (bar speed, band color, pauses) without disrupting the core schema.

---

## Pydantic Schemas — Workout

Source file: `backend/app/schemas/workout.py`

Pydantic schemas serve as the API contract layer. They are separate from ORM models: schemas validate and serialize API request/response data, while ORM models define database structure.

---

### SetCreate

Used in: `POST /v1/workouts/sessions` (nested inside `ExerciseEntryCreate`)

The request body for recording a single set.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `set_number` | int | ≥ 1 | Set sequence number |
| `weight` | float | > 0 | Load lifted |
| `reps` | int | ≥ 1 | Reps completed |
| `rpe` | Optional[float] | 1.0–10.0 | Rate of Perceived Exertion |
| `rir` | Optional[int] | ≥ 0 | Reps In Reserve |
| `metadata` | Optional[dict] | — | Arbitrary extensible set-level data |

---

### SetResponse

Used in: responses containing set data

The API response shape for a set. Omits `metadata` from the response (internal detail).

| Field | Type | Description |
|---|---|---|
| `id` | UUID | Set's database ID |
| `set_number` | int | Set sequence number |
| `weight` | float | Load lifted |
| `reps` | int | Reps completed |
| `rpe` | Optional[float] | Rate of Perceived Exertion |
| `rir` | Optional[int] | Reps In Reserve |

`from_attributes = True` enables direct construction from the ORM `Set` model.

---

### ExerciseEntryCreate

Used in: `POST /v1/workouts/sessions` (nested inside `SessionCreate`)

Request body for one exercise performed in a session.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `exercise_id` | UUID | — | References the canonical `Exercise` |
| `order_index` | int | ≥ 0 | Position in the workout |
| `sets` | list[SetCreate] | min 1 item | All sets performed for this exercise |

---

### ExerciseEntryResponse

Used in: responses containing exercise entry data

| Field | Type | Description |
|---|---|---|
| `id` | UUID | Entry's database ID |
| `exercise_id` | UUID | Canonical exercise reference |
| `order_index` | int | Position in the workout |
| `sets` | list[SetResponse] | All sets |

---

### SessionCreate

Used in: `POST /v1/workouts/sessions`

The top-level request body for logging a complete workout session.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `training_block_id` | UUID | — | Which block this session belongs to |
| `date` | datetime | not in future | When the session occurred |
| `exercises` | list[ExerciseEntryCreate] | min 1 item | Exercises performed (ordered) |
| `notes` | Optional[str] | max 2000 chars | Free-text session notes |
| `metadata` | Optional[dict] | — | Extensible session-level context |

**Validator:** `date_not_in_future` — raises `ValueError` if `date` is after the current time. Prevents accidental future-dated entries.

---

### SessionResponse

Used in: `POST /v1/workouts/sessions` response, `GET /v1/workouts/sessions/{id}`

Full session detail including nested exercise entries and sets.

| Field | Type | Description |
|---|---|---|
| `id` | UUID | Session's database ID |
| `training_block_id` | UUID | Parent training block |
| `user_id` | UUID | Owning user |
| `date` | datetime | Session date |
| `notes` | Optional[str] | Session notes |
| `exercise_entries` | list[ExerciseEntryResponse] | Full nested exercise and set data |
| `created_at` | datetime | Record creation timestamp |

---

### SessionListResponse

Used in: `GET /v1/workouts/sessions` (list endpoint)

Lightweight session summary for list views — avoids loading all nested set data.

| Field | Type | Description |
|---|---|---|
| `id` | UUID | Session's database ID |
| `date` | datetime | Session date |
| `notes` | Optional[str] | Session notes |
| `exercise_count` | int | Number of distinct exercises performed |
| `created_at` | datetime | Record creation timestamp |

---

### ExerciseResponse

Used in: `GET /v1/workouts/exercises`, `GET /v1/workouts/exercises/{id}`

| Field | Type | Description |
|---|---|---|
| `id` | UUID | Exercise's database ID |
| `canonical_name` | str | Official exercise name |
| `muscle_group` | str | Muscle group name (denormalized from `MuscleGroup.name`) |
| `aliases` | list[str] | All alternate names for this exercise |

---

## Pydantic Schemas — Progression

Source file: `backend/app/schemas/progression.py`

These schemas represent the output of the progression engine and rule configuration inputs.

---

### EvidencePoint

A single data point used as evidence for a progression recommendation. Captures the specific set/session that triggered or informed the rule.

| Field | Type | Description |
|---|---|---|
| `session_id` | UUID | Which session this data point came from |
| `date` | datetime | Session date |
| `weight` | float | Weight lifted in this set |
| `reps` | int | Reps completed |
| `rpe` | Optional[float] | RPE if recorded |
| `set_number` | int | Which set number this was |

**Purpose:** Makes recommendations auditable. A user can see exactly which past sets led to the current recommendation.

---

### Recommendation

The core output of the progression engine. Combines the rule's decision with the evidence and explanation that make it transparent.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | — | Recommendation's unique ID (for override tracking) |
| `exercise_id` | UUID | — | Which exercise this recommendation is for |
| `user_id` | UUID | — | Which user this is for |
| `recommendation_text` | str | — | Short human-readable action, e.g. `"Increase weight to 135 lbs"` |
| `trigger_condition` | str | — | What condition fired the rule, e.g. `"All sets completed at target reps for 3 sessions"` |
| `evidence_data_points` | list[EvidencePoint] | — | The specific sets that informed this recommendation |
| `confidence` | float | 0.0–1.0 | The engine's confidence score for this recommendation |
| `rule_name` | Literal | one of four values | Which progression algorithm produced this recommendation |
| `structured_reasoning` | dict | — | Raw rule output before explanation generation — the full internal reasoning object |
| `natural_language_explanation` | str | — | Claude-generated 2–3 sentence coaching explanation of the recommendation |
| `created_at` | datetime | — | When the recommendation was generated |

**`rule_name` values:** `"linear"`, `"double_progression"`, `"rpe_based"`, `"step_loading"`

**Design notes:**
- `structured_reasoning` is the output of the progression engine before it is passed to Claude. It is stored so the system remains functional even if the Claude API is unavailable (fallback explanations can be generated from it).
- `natural_language_explanation` is the Claude-generated text — a coaching-voice interpretation of `structured_reasoning`.

---

### TrendResponse

Statistical trend analysis for a given exercise metric over time.

| Field | Type | Description |
|---|---|---|
| `metric` | Literal | One of `"weight"`, `"volume"`, `"estimated_1rm"` |
| `slope` | float | Rate of change per session (positive = improving, negative = declining) |
| `significance` | float | p-value from regression analysis — lower values mean the trend is statistically real (not noise) |
| `classification` | Literal | One of `"progressing"`, `"stalling"`, `"regressing"` |

**`metric` definitions:**
- `weight` — the actual load lifted (in user's unit)
- `volume` — `sets × reps × weight` per session
- `estimated_1rm` — `weight × (1 + reps / 30)`, the Epley formula for estimated one-rep max

---

### ProgressionOverrideRequest

Used when a user disagrees with a recommendation and wants to override it.

| Field | Type | Constraints | Description |
|---|---|---|---|
| `recommendation_id` | UUID | — | Which recommendation is being overridden |
| `reason` | str | 1–500 chars | Required explanation from the user for why they are overriding |

**Design note:** Requiring a reason creates an audit trail and future training data for improving the engine.

---

### LinearProgressionConfig

Configuration for the **Linear Progression** rule.

**Rule logic:** Increase weight by `weight_increment` whenever all `required_sets` × `required_reps` are completed.

| Field | Type | Default | Description |
|---|---|---|---|
| `rule_name` | Literal["linear"] | `"linear"` | Fixed discriminator field |
| `weight_increment` | float (> 0) | `5.0` | How much to increase weight (in user's unit) |
| `required_sets` | int (≥ 1) | `3` | Number of sets that must all be completed |
| `required_reps` | int (≥ 1) | `5` | Reps per set that must be hit |

---

### DoubleProgressionConfig

Configuration for the **Double Progression** rule.

**Rule logic:** First increase reps within the `[min_reps, max_reps]` range. Once `max_reps` is achieved across sets, increase weight by `weight_increment` and reset reps to `min_reps`.

| Field | Type | Default | Description |
|---|---|---|---|
| `rule_name` | Literal["double_progression"] | `"double_progression"` | Fixed discriminator field |
| `min_reps` | int (≥ 1) | `8` | Lower bound of the rep range |
| `max_reps` | int (≥ 1) | `12` | Upper bound of the rep range; must be > `min_reps` |
| `weight_increment` | float (> 0) | `5.0` | Weight increase when top of rep range is reached |

**Validation:** `model_post_init` raises `ValueError` if `max_reps <= min_reps`.

---

### RPEBasedConfig

Configuration for the **RPE-Based Autoregulation** rule.

**Rule logic:** Compare recent average RPE against `target_rpe`. If actual RPE is consistently below target (effort too easy), increase weight. If above target, reduce or hold.

| Field | Type | Default | Description |
|---|---|---|---|
| `rule_name` | Literal["rpe_based"] | `"rpe_based"` | Fixed discriminator field |
| `target_rpe` | float (1.0–10.0) | `8.0` | The desired exertion level |
| `weight_increment` | float (> 0) | `5.0` | Adjustment size when load changes |
| `session_window` | int (≥ 1) | `3` | How many recent sessions to average RPE over |

---

### StepLoadingConfig

Configuration for the **Step Loading** rule.

**Rule logic:** Hold weight constant for `hold_sessions` consecutive sessions before increasing by `weight_increment`. Suitable for exercises where more gradual adaptation is preferred.

| Field | Type | Default | Description |
|---|---|---|---|
| `rule_name` | Literal["step_loading"] | `"step_loading"` | Fixed discriminator field |
| `hold_sessions` | int (≥ 1) | `3` | Sessions to hold at current weight before progressing |
| `weight_increment` | float (> 0) | `5.0` | Weight increase after the hold period |

---

## Cross-Cutting Design Patterns

### Soft Deletes
All user-owned entities (`User`, `Program`, `TrainingBlock`, `Session`, `ExerciseEntry`, `Set`) have a `deleted: bool` column. Filtering `WHERE deleted = false` is applied in queries. This preserves historical data and supports recovery.

### JSONB Extensibility
`Session.metadata_` and `Set.metadata_` use PostgreSQL JSONB to capture contextual data (sleep quality, stress level, bar speed) without requiring schema migrations. `UserPreferences.rule_configurations` similarly uses JSONB to store per-exercise rule configuration.

### UUID Primary Keys
All tables use UUID v4 as primary keys. This avoids sequential ID leakage in API responses and supports distributed ID generation.

### Timezone-Aware Timestamps
All `DateTime` columns use `timezone=True`. All datetimes are stored and compared in UTC.

### Schema / Model Separation
ORM models (in `app/models/`) own database structure. Pydantic schemas (in `app/schemas/`) own API contract. There is intentional duplication between them — this decouples the database representation from the API shape and prevents internal database details from leaking into the API.
