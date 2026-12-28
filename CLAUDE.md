# CLAUDE.md

## Project Overview

This repository contains the **Explainable Training Intelligence Engine**, a full-stack application that analyzes workout data and generates training progression recommendations with transparent explanations.

The system combines:

* rule-based progression algorithms
* statistical analysis of training history
* AI-generated explanations

The goal is **trust through transparency**: users understand *what recommendation is made and why.*

Full details are documented in:

* `requirements.md` – product requirements and user stories
* `design.md` – architecture, data models, and component design

---

# Tech Stack

### Frontend

* Vite + React (SPA)
* TypeScript
* Recharts for visualizations
* Tailwind CSS for styling

### Backend

* Python
* FastAPI
* Pydantic validation
* Async endpoints

### Database

* PostgreSQL
* JSONB fields for extensible metadata
* Time-series optimized indexing

### AI Integration

* Claude API
* Used only for generating natural-language explanations from structured reasoning

---

# Architecture Overview

The system has four major layers:

1. **Frontend**

   * Workout logging UI
   * Progress charts
   * Recommendation display

2. **Backend API**

   * FastAPI REST endpoints
   * JWT authentication
   * Pydantic validation

3. **Progression Engine**

   * Rule implementations (Linear, Double Progression, RPE-Based, Step Loading)
   * Statistical analysis
   * Recommendation generator
   * ProfileAdjuster — modifies rule_config based on UserProfile before rule dispatch

4. **Explanation Layer**

   * Formats reasoning data
   * Calls Claude API
   * Provides fallback explanations if API unavailable

Database: PostgreSQL storing hierarchical workout data.

---

# Core Domain Concepts

Important entities:

User → Program → Training_Block → Session → Exercise_Entry → Set

Key terms:

* **Recommendation**: a structured decision describing training changes
* **Rule**: progression algorithm (Linear, Double Progression, RPE-Based, Step Loading)
* **Structured Reasoning**: raw rule output before explanation generation
* **Estimated 1RM**: weight × (1 + reps / 30)
* **Volume**: sets × reps × weight
* **UserProfile**: dataclass (age, sex, body_weight_kg, training_frequency_per_week, primary_goal) stored in `user_preferences`. Loaded before the engine runs.
* **ProfileAdjuster**: stateless transformer that takes a `rule_config` dict + `UserProfile` and returns a modified `rule_config` dict. Runs in `progression_service.py` before engine dispatch. The four rules are never modified.
* **primary_goal**: one of `"strength"` | `"hypertrophy"` | `"endurance"`. Drives rep-range defaults in ProfileAdjuster.

---

# Progression Algorithms

The system currently supports four rule types:

### Linear Progression

Increase weight when all sets and reps are completed.

### Double Progression

Work within a rep range.
Increase reps first, then weight.

### RPE-Based Autoregulation

Adjust load depending on perceived exertion.

### Step Loading

Hold weight constant for several sessions before increasing.

---

# Development Principles

Claude should follow these rules when modifying or generating code:

### 1. Keep the system explainable

Every recommendation must include:

* rule name
* trigger condition
* evidence data
* confidence score
* structured reasoning

### 2. Maintain deterministic progression logic

Progression rules must be:

* testable
* deterministic
* independent from the Claude API

Claude is only used for explanation generation.

### 3. Prefer clear architecture

Follow the layered structure:

```
API Layer
Progression Engine
Statistical Analysis
Explanation Layer
Database
```

Do not mix rule logic with API code.

### 4. Favor explicit typing

Use:

* TypeScript interfaces on frontend
* Pydantic models on backend

### 5. Profile adjustments happen outside the rules

`ProfileAdjuster` operates on the `rule_config` dict before it is passed to the engine. Rules receive only parameters — they have no knowledge of the user's age, goal, or frequency. This keeps rules independently testable and prevents profile logic from leaking into rule implementations.

---

# Backend Conventions

### API Structure

All endpoints are versioned:

```
/v1/workouts
/v1/progression
/v1/explanations
/v1/users
```

Important endpoints:

```
POST /v1/workouts/sessions
GET  /v1/progression/{exercise_id}
GET  /v1/workouts/exercises/{exercise_id}/history
```

### Validation

All request bodies must use **Pydantic models**.

### Error handling

Return structured JSON errors:

```
{
  "error": "description",
  "code": "ERROR_TYPE"
}
```

### Performance goals

* progression requests <200ms p95
* workout logging <500ms p95

---

# Database Guidelines

Use PostgreSQL with the following practices:

* JSONB fields for extensibility
* soft deletes (`deleted` boolean)
* indexed time-series queries
* strong foreign-key constraints

Common query pattern:

```
(user_id, exercise_id, date)
```

---

# Explanation Generation

Claude is used only for **natural language explanations**.

Input:

* structured reasoning from progression engine

Output:

* short, plain-language explanation (2–3 full sentences)

If the Claude API fails:

* fallback to plain-language sentences built from the structured reasoning
* system must remain functional.

---

# Testing Requirements

Progression logic must include unit tests.

Requirements:

* deterministic inputs → deterministic outputs
* edge case coverage
* statistical analysis validation
* > 90% coverage for rule implementations

---

# Coding Guidelines

### General

* prioritize clarity over cleverness
* write self-documenting code
* include docstrings for backend classes

### Python

* FastAPI async endpoints
* Pydantic models for all API schemas
* services separated from routes

### TypeScript

* strict typing
* reusable React components
* hooks for data fetching

---

# How It Works

The system operates through three sequential flows triggered by user actions.

### 1. Workout Logging Flow

```
User submits session →
Frontend validates form state →
POST /v1/workouts/sessions with SessionCreate body →
Pydantic validates (weights > 0, reps ≥ 1, date not in future) →
Backend persists: Session → ExerciseEntry[] → Set[] in a single transaction →
Response returns full SessionResponse with nested entries
```

### 2. Recommendation Generation Flow

```
User requests recommendation for an exercise →
GET /v1/progression/{exercise_id} →
RecommendationGenerator.generate(user_id, exercise_id) →
  → Loads user's rule config from UserPreferences.rule_configurations (JSONB)
  → Loads UserProfile from user_preferences (age, sex, body_weight_kg, training_frequency_per_week, primary_goal)
  → ProfileAdjuster.adjust(rule_config, user_profile) → returns modified rule_config dict
  → Selects the correct Rule class (Linear / Double / RPE / Step)
  → Rule.evaluate(exercise_history) → produces structured_reasoning dict
  → StatisticalAnalyzer computes trend (slope, p-value, classification)
  → Recommendation object assembled with evidence_data_points and confidence
  → ClaudeExplanationGenerator.generate_explanation(structured_reasoning) →
      → If Claude API responds: returns 2–3 sentence coaching explanation
      → If Claude API fails: format_fallback() explains structured_reasoning in plain sentences
Response returned — system is always functional regardless of Claude availability
```

### 3. Progress Visualization Flow

```
User opens progress chart →
GET /v1/workouts/exercises/{exercise_id}/history?metric=estimated_1rm →
Backend queries (user_id, exercise_id, date) composite index →
Aggregates per-session: weight, volume (sets × reps × weight), estimated 1RM (weight × (1 + reps / 30)) →
Returns [{date, value}] array →
Frontend renders Recharts line chart with zoom/pan
```

### Explanation Layer Detail

The Claude API is called **only after** the progression engine has already made its deterministic decision. Claude's role is translation — not reasoning. The `structured_reasoning` dict is always stored so explanations can be regenerated or displayed as fallback text without any API dependency.

The system prompt is `SYSTEM_PROMPT` in `backend/app/services/explanation/claude_generator.py`. It asks for 2–3 short, complete sentences in everyday words: what to do next session, then why. Claude must not use jargon or field names, change the recommendation, or add advice that is not in the data.

The fallback text follows the same style. `FALLBACK_REASONS` in the same file holds one plain-language reason per `trigger_condition`, so every new trigger needs an entry there.

---

# When Claude Makes Changes

When generating or editing code:

1. Read `requirements.md`
2. Read `design.md`
3. Ensure the change matches the architecture
4. Maintain compatibility with the database schema
5. Preserve deterministic progression logic

---

# Plan Mode: How to Break Down and Complete Tasks

For any non-trivial change, use Plan Mode before writing code. This prevents wasted work and keeps changes architecturally consistent.

### When to Enter Plan Mode

Enter Plan Mode (`/plan`) for:

* new endpoints or API routes
* new progression rules or changes to existing rule logic
* database schema changes or new migrations
* changes that touch more than two files
* anything that affects the `Recommendation` output shape

Skip Plan Mode for:

* fixing a typo or renaming a variable
* updating a docstring
* adding a unit test for existing logic

### Plan Mode Workflow

```
1. State the goal in one sentence
2. Read relevant files — do not guess at structure
   - Check design.md for the affected layer
   - Check the actual model/schema files before proposing changes
3. Identify every file that will change
4. List changes per file as bullet points
5. Identify risks:
   - Does this touch the Recommendation schema? (frontend + backend both affected)
   - Does this add a DB column? (migration required)
   - Does this change rule output? (tests must be updated)
6. Get confirmation before exiting Plan Mode
7. Execute changes file by file, mark each complete
```

### Task Breakdown Template

For a well-scoped task, the plan should answer:

| Question | Example answer |
|---|---|
| What layer is affected? | Progression Engine |
| Which files change? | `rules/linear.py`, `schemas/progression.py`, `tests/test_linear.py` |
| Does the DB schema change? | No |
| Does the API contract change? | No — internal only |
| What is the rollback if this breaks? | Revert `rules/linear.py`, tests will catch regression |

### Constraints on Planning

* Do not propose changes to files you have not read in the current session.
* If a plan requires more than 8 files to change, split it into two separate tasks.
* Progression rule changes must always include a test update in the same plan.
* Schema changes that affect `Recommendation` must note all consumers (backend schema, TypeScript interface, any component that renders recommendation data).

---

# Phase 6 Implementation Sequence

Phase 6 features must be implemented in this order due to architectural dependencies:

| Sub-phase | Feature | Dependency |
|---|---|---|
| 6.1 | JWT authentication | Unblocks all user-identity-dependent features |
| 6.2 | User Profile + ProfileAdjuster | Requires authenticated user_id from 6.1 |
| 6.3 | Data export, structured logging, enhanced /health | Requires real user identity |

Do not implement Phase 6.2 before Phase 6.1. Profile adjustments are only meaningful when the `user_id` is a verified JWT claim, not a raw query parameter.

---

# Phase 7 Implementation Sequence

Phase 7 introduces the ML progression pipeline. It must follow Phase 6.1 and 6.2 because the ML feature vector includes `UserProfile` fields (age, goal, frequency) that are only available after those s are complete.

| Sub-phase | Feature | Dependency |
|---|---|---|
| 7.1 | ML Infrastructure | Phase 6.2 (UserProfile required for feature extraction) |
| 7.2 | Pipeline Integration | Phase 7.1 (infrastructure must exist before wiring) |

### Phase 7 Key Constraints

* **Cold-start threshold**: `MLProgressionRule` falls back to `LinearProgressionRule` when `history_length < 10`. Do not remove this fallback.
* **Confidence threshold**: Fall back to rules when model confidence < 0.7. This threshold is configurable but must not be set to 0.
* **Background tasks only**: `MLTrainingPipeline.incremental_update()` must always run as a FastAPI `BackgroundTask`, never in the request path. The `POST /v1/workouts/sessions` p95 target is 500ms — model updates must not block it.
* **No schema change required**: The global model is stored at `backend/ml_models/global_model.pkl`. No DB migration needed for Phase 7.
* **`rule_name` Literal**: When adding `"ml_model"`, update both `backend/app/schemas/progression.py` and the TypeScript `RuleConfiguration` interface in `frontend/src/types/index.ts`.
* **Explainability preserved**: `MLProgressionRule` must populate `structured_reasoning.extra["ml_evidence"]` with top-3 feature importances. Claude's system prompt should be updated to reference ML evidence when present.

### Phase 7 Commit Scope

Add `ml` to the allowed commit scopes for Phase 7 changes. Examples:

```
feat(ml): add MLFeatureExtractor with 18-element feature vector
feat(engine): register ml_model rule in ProgressionEngine
feat(api): trigger incremental model update on session submission
test(ml): unit tests for LabelGenerator outcome labeling logic
```

---

# Change History Tracking

Every meaningful change to this codebase must be traceable. Changes are recorded in **`CHANGELOG.md`** at the project root, organized by phase. Follow these conventions.

### Commit Convention

Use the format:

```
<type>(<scope>): <short description>

<optional body — what changed and why>
```

Types:

| Type | When to use |
|---|---|
| `feat` | New feature or endpoint |
| `fix` | Bug fix |
| `refactor` | Code restructure with no behavior change |
| `test` | Adding or updating tests |
| `schema` | Database schema or migration change |
| `docs` | Documentation only |
| `config` | Config, environment, or dependency change |

Scopes: `engine`, `api`, `db`, `frontend`, `explanation`, `auth`, `tests`, `ml`

Examples:

```
feat(engine): add RPE-based autoregulation rule
schema(db): add composite index on (user_id, exercise_id, date)
fix(explanation): use fallback when Claude API times out
test(engine): add edge cases for double progression at max reps
```

### What to Record When Making a Change

Before committing, verify:

- [ ] All affected tests pass
- [ ] If a schema changed, a migration file exists
- [ ] If the `Recommendation` shape changed, both the Pydantic schema and TypeScript interface are updated
- [ ] If a new rule was added, it is registered in `UserPreferences.rule_configurations` docs and the `rule_name` Literal in `schemas/progression.py`
- [ ] `design.md` is updated if the architecture changed (new component, new data flow, new dependency)

### Tracking Architectural Decisions

For decisions that affect the system's design (choosing a rule algorithm, changing the explanation prompt strategy, adding a new entity), add a brief note to the **Architectural Decisions** section of `CHANGELOG.md` using this format:

```
## Decision: <title>
Date: YYYY-MM-DD
Status: Accepted | Superseded

### Context
Why this decision needed to be made.

### Decision
What was chosen.

### Consequences
What this enables and what tradeoffs it introduces.
```

---

# Future Extensions

Planned improvements may include:

* fatigue modeling
* readiness scoring
* per-user ML model fine-tuning (Phase 7 ships a global model; per-user adaptation is deferred)
* coaching feedback loops
* wearable integration
* user profile-driven parameter adjustment (implemented in Phase 6.2 — see ProfileAdjuster)

> ML-based progression is no longer a future extension — it is planned in Phase 7. See the Phase 7 Implementation Sequence above.

---

# Summary

This system is a **transparent training intelligence platform**.

Key principles:

* explainable recommendations
* deterministic progression rules
* statistical training analysis
* AI-assisted explanation generation
* high-quality developer architecture
