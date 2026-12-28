# Design Document: Explainable Training Intelligence Engine

## Overview

The Explainable Training Intelligence Engine is a full-stack web application that analyzes workout data and provides intelligent progression recommendations with transparent, natural language explanations. The system bridges the gap between rigid training programs and unstructured training by applying rule-based progression logic, statistical trend analysis, and AI-powered explanation generation.

The architecture consists of four primary layers:

1. **Frontend Layer**: Vite + React SPA with TypeScript components, Recharts visualizations, Tailwind CSS, and responsive mobile-first design
2. **Backend Layer**: Python FastAPI server implementing RESTful API endpoints with request validation and authentication
3. **Progression Engine Layer**: Rule-based recommendation system (Linear, Double Progression, RPE-Based, Step Loading) with statistical trend analysis and profile-driven parameter adjustment via ProfileAdjuster
4. **Data Layer**: PostgreSQL database with JSONB support for flexible metadata storage and time-series optimization

The core innovation is the Explanation Generator, which transforms structured reasoning from the Progression Engine into conversational coaching-style explanations using the Claude API. This creates trust through transparency: users understand not just what to do, but why.

## Architecture

### System Architecture Diagram

```mermaid
graph TB
    subgraph "Frontend Layer"
        UI[Vite + React UI Components]
        Charts[Recharts Visualizations]
        State[React State Management]
    end

    subgraph "Backend Layer"
        API[FastAPI REST API]
        Auth[JWT Authentication]
        Validation[Pydantic Validation]
    end

    subgraph "Progression Engine Layer"
        Rules[Rule Implementations]
        Stats[Statistical Analysis]
        Recommender[Recommendation Generator]
        ProfileAdj[ProfileAdjuster]
    end

    subgraph "Explanation Layer"
        Formatter[Structured Formatter]
        Claude[Claude API Client]
        Cache[Explanation Cache]
    end

    subgraph "Data Layer"
        DB[(PostgreSQL)]
        Indexes[Time-Series Indexes]
    end

    UI --> API
    Charts --> API
    API --> Auth
    API --> Validation
    API --> Rules
    API --> Stats
    ProfileAdj --> Rules
    Rules --> Recommender
    Stats --> Recommender
    Recommender --> Formatter
    Formatter --> Claude
    Formatter --> Cache
    API --> DB
    Stats --> DB
```

### Data Flow

1. **Workout Logging Flow**: User logs workout → Frontend validates → API endpoint receives → Backend validates with Pydantic → Database persists with referential integrity checks
2. **Recommendation Generation Flow**: User requests recommendations → API queries recent sessions → `ProfileAdjuster` modulates rule config from `UserProfile` → configured rule evaluates history → Statistical analysis enriches reasoning → Recommendation assembled with evidence data points → Explanation Generator formats reasoning → Claude API generates natural language → Response returned with fallback on failure
3. **Visualization Flow**: User views dashboard → API queries time-series data → Backend aggregates metrics → Frontend renders charts with Recharts → User interacts with zoom/pan

### Technology Stack Rationale

- **Vite + React (SPA)**: Fast dev server, simple SPA setup, zero SSR complexity — the FastAPI backend is a full REST API so there are no benefits to SSR/built-in API routes. Excellent TypeScript support via `react-ts` template
- **FastAPI**: High-performance async Python framework, automatic OpenAPI documentation, Pydantic integration for validation
- **PostgreSQL with JSONB**: Relational integrity for hierarchical data, flexible JSONB for extensible metadata, excellent time-series query performance with proper indexing
- **Recharts**: React-native charting library with responsive design, touch-friendly interactions, extensive customization
- **Claude API**: State-of-the-art language model with strong reasoning capabilities, coaching-style tone, reliable API with streaming support

## Components and Interfaces

### Frontend Components

#### WorkoutLogger Component
- **Purpose**: Primary interface for logging workout sessions
- **Props**: `userId: string`, `onSessionSaved: (sessionId: string) => void`
- **State**: Current session data, exercise list, validation errors
- **Key Methods**:
  - `addExercise(exerciseId: string): void` - Adds exercise to current session
  - `addSet(exerciseEntryId: string, weight: number, reps: number, rpe?: number): void` - Logs a set
  - `saveSession(): Promise<void>` - Validates and persists session to backend
- **Interactions**: Calls `/v1/workouts/sessions` POST endpoint, `/v1/workouts/exercises` GET endpoint

#### RecommendationCard Component
- **Purpose**: Displays a single progression recommendation with explanation
- **Props**: `recommendation: Recommendation`, `onAccept: () => void`, `onOverride: (reason: string) => void`
- **State**: Expanded state for showing structured reasoning
- **Key Methods**:
  - `toggleExpanded(): void` - Shows/hides raw evidence data
  - `handleAccept(): void` - Marks recommendation as accepted
  - `handleOverride(reason: string): void` - Logs override with user reason
- **Interactions**: Calls `/v1/progression/accept` and `/v1/progression/override` endpoints

#### RuleSettingsForm Component
- **Purpose**: Shows the exercise's progression rule and lets the user change it
- **Props**: `exerciseId: string`, `onSaved: () => void`
- **Behaviour**: Blank settings use the defaults, which are shown as placeholders. Lists any settings changed by the user's profile. The parent reloads the recommendation after a save.
- **Interactions**: Calls `/v1/progression/{exercise_id}/rule` GET and PUT endpoints

#### ProgressChart Component
- **Purpose**: Renders time-series charts for exercise metrics
- **Props**: `exerciseId: string`, `metric: 'weight' | 'volume' | 'estimated1rm'`, `dateRange: DateRange`
- **State**: Chart data, loading state, zoom level
- **Key Methods**:
  - `fetchData(exerciseId: string, dateRange: DateRange): Promise<ChartData>` - Loads time-series data
  - `handleZoom(domain: [number, number]): void` - Updates chart zoom level
- **Interactions**: Calls `/v1/workouts/exercises/{exerciseId}/history` GET endpoint

### Backend API Endpoints

#### POST /v1/workouts/sessions
- **Purpose**: Create a new workout session
- **Request Body**: `SessionCreate` Pydantic model with date, exercises, sets
- **Response**: `Session` object with generated ID and timestamps
- **Validation**: Required fields, date format, weight/reps positive integers, RPE 1-10 range
- **Authorization**: JWT token required, user can only create sessions for themselves

#### GET and PUT /v1/progression/{exercise_id}/rule
- **Purpose**: Read or replace the user's progression rule for an exercise
- **Request Body (PUT)**: `RuleConfiguration` (`rule_name` plus any settings to change from their defaults)
- **Response**: `RuleSettings`
- **Storage**: `user_preferences.rule_configurations[exercise_id]`, holding only the settings the user set, so later changes to defaults still apply. Exercises without an entry use linear progression.
- **Errors**: 404 `EXERCISE_NOT_FOUND`; 422 for unknown rules, unknown settings, or invalid values
- **Authorization**: JWT token required

#### GET /v1/progression/{exercise_id}
- **Purpose**: Get current progression recommendation for an exercise
- **Path Parameters**: `exercise_id: string`
- **Query Parameters**: `user_id: string` (extracted from JWT)
- **Response**: `Recommendation` object with natural language explanation
- **Logic**: Queries recent sessions → Applies configured rule → Runs statistical analysis → Generates recommendation → Formats explanation
- **Performance**: 200ms p95 target, uses database indexes for time-series queries

#### GET /v1/workouts/exercises/{exercise_id}/history
- **Purpose**: Get time-series data for an exercise
- **Path Parameters**: `exercise_id: string`
- **Query Parameters**: `start_date: date`, `end_date: date`, `metric: string`
- **Response**: Array of `{date: string, value: number}` objects
- **Logic**: Queries Exercise_Entry and Set tables with date range filter, aggregates by session date

### Progression Engine Components

#### LinearProgressionRule Class
- **Purpose**: Implements linear progression algorithm
- **Configuration**: `weight_increment: float`, `required_sets: int`, `required_reps: int`
- **Key Methods**:
  - `evaluate(exercise_history: List[Session]) -> Recommendation` - Analyzes recent sessions and generates recommendation
  - `check_completion(session: Session) -> bool` - Verifies if prescribed work was completed
  - `calculate_confidence(sessions: List[Session]) -> float` - Computes confidence score based on consistency
- **Output**: Recommendation with trigger condition, evidence sets, confidence level

#### StatisticalAnalyzer Class
- **Purpose**: Computes trends and aggregate metrics
- **Key Methods**:
  - `calculate_trend(data: List[DataPoint], window: int) -> Trend` - Linear regression over time window
  - `calculate_volume(session: Session, exercise_id: str) -> float` - Sum of sets × reps × weight
  - `estimate_1rm(weight: float, reps: int) -> float` - Epley formula: weight × (1 + reps / 30)
  - `detect_stall(exercise_history: List[Session], threshold: int) -> bool` - Identifies lack of progress
- **Output**: Trend objects with slope, significance, classification (progressing/stalling/regressing)

#### RecommendationGenerator Class
- **Purpose**: Orchestrates rule evaluation and recommendation creation
- **Key Methods**:
  - `generate(user_id: str, exercise_id: str) -> Recommendation` - Main entry point
  - `select_rule(exercise_id: str, user_id: str) -> Rule` - Retrieves user's configured rule for exercise
  - `enrich_with_stats(recommendation: Recommendation, exercise_history: List[Session]) -> Recommendation` - Adds statistical context
- **Dependencies**: Rule implementations, StatisticalAnalyzer, Database access

### Explanation Generator Components

#### ClaudeExplanationGenerator Class
- **Purpose**: Transforms structured reasoning into natural language
- **Configuration**: API key, model version, system prompt, rate limits
- **Key Methods**:
  - `generate_explanation(structured_reasoning: dict) -> str` - Sends to Claude API and returns natural language
  - `format_fallback(structured_reasoning: dict) -> str` - Creates readable structured display when API unavailable
  - `check_cache(reasoning_hash: str) -> Optional[str]` - Retrieves cached explanation if available
- **System Prompt**: `SYSTEM_PROMPT` in `claude_generator.py`. Asks for 2-3 short, complete sentences in everyday words: what to do next session, then why. Claude must not change the recommendation or add advice.
- **Fallback Text**: `FALLBACK_REASONS` holds one plain-language reason per `trigger_condition`. New triggers need an entry; a unit test checks this.
- **Error Handling**: Circuit breaker pattern, automatic fallback, request queuing during outages

## Data Models

### Database Schema

```mermaid
erDiagram
    User ||--o{ Program : creates
    Program ||--o{ Training_Block : contains
    Training_Block ||--o{ Session : contains
    Session ||--o{ Exercise_Entry : contains
    Exercise_Entry ||--o{ Set : contains
    Exercise ||--o{ Exercise_Entry : performed_in
    Exercise ||--o{ Exercise_Alias : has_aliases
    Exercise }o--|| Muscle_Group : targets
    User ||--o{ User_Preferences : has
    
    User {
        uuid id PK
        string email
        string password_hash
        timestamp created_at
        timestamp updated_at
        boolean deleted
    }
    
    Program {
        uuid id PK
        uuid user_id FK
        string name
        text description
        timestamp created_at
        boolean deleted
    }
    
    Training_Block {
        uuid id PK
        uuid program_id FK
        string name
        date start_date
        date end_date
        text goals
        timestamp created_at
        boolean deleted
    }
    
    Session {
        uuid id PK
        uuid training_block_id FK
        uuid user_id FK
        timestamp date
        jsonb metadata
        text notes
        timestamp created_at
        boolean deleted
    }
    
    Exercise_Entry {
        uuid id PK
        uuid session_id FK
        uuid exercise_id FK
        int order_index
        timestamp created_at
        boolean deleted
    }
    
    Set {
        uuid id PK
        uuid exercise_entry_id FK
        int set_number
        float weight
        int reps
        float rpe
        int rir
        jsonb metadata
        timestamp created_at
        boolean deleted
    }
    
    Exercise {
        uuid id PK
        string canonical_name
        uuid muscle_group_id FK
        timestamp created_at
    }
    
    Exercise_Alias {
        uuid id PK
        uuid exercise_id FK
        string alias_name
    }
    
    Muscle_Group {
        uuid id PK
        string name
    }
    
    User_Preferences {
        uuid id PK
        uuid user_id FK
        string experience_level
        jsonb rule_configurations
        string unit_system
        timestamp updated_at
    }
```

### Key Data Model Decisions

1. **JSONB for Extensibility**: Session.metadata and Set.metadata use JSONB to allow users to add custom fields (e.g., sleep quality, stress level) without schema migrations
2. **Soft Deletes**: All user-facing entities have a `deleted` boolean to support undo functionality and data recovery
3. **Hierarchical Structure**: Strict parent-child relationships enforce data integrity and enable efficient cascading queries
4. **Separate Exercise and Exercise_Alias**: Canonical exercise names prevent duplication while aliases support user flexibility
5. **Indexed Time-Series Queries**: Composite indexes on (user_id, exercise_id, date) optimize the most common query pattern

### TypeScript Interfaces

```typescript
interface Recommendation {
  id: string;
  exerciseId: string;
  userId: string;
  recommendationText: string;
  triggerCondition: string;
  evidenceDataPoints: EvidencePoint[];
  confidence: number; // 0.0 to 1.0
  ruleName: string;
  structuredReasoning: Record<string, any>;
  naturalLanguageExplanation: string;
  createdAt: string;
}

interface EvidencePoint {
  sessionId: string;
  date: string;
  weight: number;
  reps: number;
  rpe?: number;
  setNumber: number;
}

interface Trend {
  metric: 'weight' | 'volume' | 'estimated1rm';
  slope: number;
  significance: number; // p-value
  classification: 'progressing' | 'stalling' | 'regressing';
  dataPoints: DataPoint[];
}

// One interface per rule, told apart by rule_name. Full definitions are in
// frontend/src/types/index.ts and backend/app/schemas/progression.py.
type RuleConfiguration =
  | LinearProgressionConfig
  | DoubleProgressionConfig
  | RPEBasedConfig
  | StepLoadingConfig;

interface RuleSettings {
  exercise_id: string;
  config: RuleConfiguration; // only the settings the user has set
  defaults: Record<RuleName, Record<string, number | null>>;
  profile_adjustments: Record<string, number>;
}
```

### Python Models

```python
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

class SetCreate(BaseModel):
    set_number: int = Field(ge=1)
    weight: float = Field(gt=0)
    reps: int = Field(ge=1)
    rpe: Optional[float] = Field(None, ge=1, le=10)
    rir: Optional[int] = Field(None, ge=0)
    metadata: Optional[dict] = None

class ExerciseEntryCreate(BaseModel):
    exercise_id: str
    sets: List[SetCreate]

class SessionCreate(BaseModel):
    date: datetime
    training_block_id: str
    exercises: List[ExerciseEntryCreate]
    notes: Optional[str] = None
    metadata: Optional[dict] = None

class Recommendation(BaseModel):
    id: str
    exercise_id: str
    user_id: str
    recommendation_text: str
    trigger_condition: str
    evidence_data_points: List[dict]
    confidence: float = Field(ge=0.0, le=1.0)
    rule_name: str
    structured_reasoning: dict
    natural_language_explanation: str
    created_at: datetime
```

