# Requirements Document

## Introduction

The Explainable Training Intelligence Engine is a web application that analyzes workout data to automatically guide strength progression. The core value proposition is trust through transparency: every recommendation is accompanied by plain-language explanations traceable to concrete rules, statistical trends, or patterns in the user's data.

The system consists of a Vite + React (TypeScript) SPA frontend, Python FastAPI backend with a layered progression engine, PostgreSQL database, and Claude API integration for natural language explanation generation.

## Glossary

- **System**: The complete Explainable Training Intelligence Engine application
- **Frontend**: The Vite + React SPA web application interface
- **Backend**: The Python FastAPI server and progression engine
- **Database**: The PostgreSQL database with JSONB support
- **Progression_Engine**: The rule-based and statistical analysis system that generates workout recommendations
- **Explanation_Generator**: The component that transforms structured reasoning into natural language using Claude API
- **User**: A person who logs workouts and receives progression recommendations
- **Session**: A single workout instance containing multiple exercises
- **Exercise_Entry**: A specific exercise performed within a session
- **Set**: A single set of an exercise with weight, reps, and optional RPE/RIR
- **Training_Block**: A collection of sessions within a defined time period
- **Program**: A collection of training blocks
- **RPE**: Rate of Perceived Exertion (1-10 scale)
- **RIR**: Reps In Reserve (how many more reps could be performed)
- **Recommendation**: A structured decision object containing what to change, why, and supporting evidence
- **Rule**: A specific progression algorithm (Linear, Double Progression, RPE-Based, Step Loading)
- **Structured_Reasoning**: The raw data output from the Progression_Engine before natural language transformation
- **Exercise_Alias**: Alternative names for the same exercise
- **Muscle_Group**: A category of muscles targeted by exercises
- **Estimated_1RM**: Calculated one-rep maximum based on weight and reps performed
- **Volume**: Total work performed (sets × reps × weight)
- **Intensity**: Relative load as percentage of estimated 1RM or RPE level
- **Stall**: A period where no progress is made on an exercise
- **Deload**: A planned reduction in training load for recovery
- **Autoregulation**: Adjusting training based on daily readiness indicators

## Requirements

### Requirement 1: User Authentication and Profile Management

**User Story:** As a user, I want to create an account and manage my training preferences, so that I can securely access my workout data and receive personalized recommendations.

#### Acceptance Criteria

1. THE System SHALL support user registration with email and password
2. THE System SHALL support OAuth authentication via Google
3. WHEN a user registers, THE System SHALL create a user profile with default training preferences
4. THE System SHALL store user preferences including experience level, preferred progression scheme per exercise, and unit system
5. WHEN a user logs in, THE System SHALL authenticate credentials and establish a secure session
6. THE User SHALL be able to modify their training preferences at any time
7. THE System SHALL enforce password complexity requirements of minimum 8 characters with at least one number and one special character

### Requirement 2: Workout Data Model and Storage

**User Story:** As a developer, I want a well-structured database schema, so that workout data can be efficiently stored and queried for progression analysis.

#### Acceptance Criteria

1. THE Database SHALL implement a hierarchical structure: User → Program → Training_Block → Session → Exercise_Entry → Set
2. THE Database SHALL use JSONB columns on Session and Set tables for extensible metadata
3. THE Database SHALL support exercise aliases mapping multiple names to canonical exercise identifiers
4. THE Database SHALL tag exercises with Muscle_Group categories
5. THE Database SHALL implement soft deletes on all user-facing entities
6. THE Database SHALL index Session and Exercise_Entry tables by user_id, exercise_id, and date for time-series queries
7. THE Database SHALL enforce referential integrity constraints across the hierarchical structure
8. THE Database SHALL store Set data including weight, reps, and optional RPE and RIR values

### Requirement 3: Workout Logging Interface

**User Story:** As a user, I want to log my workout sessions with exercises and sets, so that the system can analyze my training data and provide recommendations.

#### Acceptance Criteria

1. WHEN a user creates a session, THE Frontend SHALL allow entry of date, time, and optional notes
2. THE Frontend SHALL allow users to add Exercise_Entry records to a session
3. WHEN adding an exercise, THE Frontend SHALL support search with Exercise_Alias matching
4. THE Frontend SHALL allow users to log multiple sets per Exercise_Entry with weight and reps
5. THE Frontend SHALL optionally allow users to log RPE or RIR per set
6. THE Frontend SHALL allow users to add custom exercises with name and Muscle_Group tags
7. WHEN a user saves a session, THE Backend SHALL validate all required fields and persist to Database
8. THE Frontend SHALL display a session history view showing past workouts in chronological order
9. THE Frontend SHALL be mobile-responsive for logging workouts on mobile devices

### Requirement 4: Linear Progression Rule Implementation

**User Story:** As a beginner user, I want the system to automatically add weight when I complete my prescribed sets and reps, so that I can progress systematically without guessing.

#### Acceptance Criteria

1. WHERE Linear Progression is selected for an exercise, WHEN the user completes all prescribed sets and reps, THE Progression_Engine SHALL recommend adding a fixed weight increment
2. THE Progression_Engine SHALL allow configuration of weight increment per exercise
3. THE Progression_Engine SHALL output a Recommendation containing the new weight, the trigger condition, the evidence sets, and confidence level
4. THE Progression_Engine SHALL set confidence to high when all prescribed sets and reps are completed
5. IF the user fails to complete prescribed sets and reps for two consecutive sessions, THEN THE Progression_Engine SHALL recommend maintaining current weight
6. THE Progression_Engine SHALL be unit-testable with deterministic inputs producing consistent outputs
7. THE Progression_Engine SHALL default to three sets of five reps (3×5) and allow required sets and reps to be configured per exercise

### Requirement 5: Double Progression Rule Implementation

**User Story:** As an intermediate user, I want to work within a rep range and increase weight when I hit the top of the range, so that I can progress while building volume capacity.

#### Acceptance Criteria

1. WHERE Double Progression is selected for an exercise, THE Progression_Engine SHALL define a rep range with minimum and maximum values
2. WHEN the user completes all sets at the maximum rep value, THE Progression_Engine SHALL recommend increasing weight and resetting to minimum reps
3. WHILE the user is within the rep range, THE Progression_Engine SHALL recommend adding reps before adding weight
4. THE Progression_Engine SHALL output Structured_Reasoning showing current rep position and range boundaries
5. THE Progression_Engine SHALL calculate confidence based on consistency across sets
6. IF the user cannot complete minimum reps for two consecutive sessions, THEN THE Progression_Engine SHALL recommend reducing weight by one increment

### Requirement 6: RPE-Based Autoregulation Rule Implementation

**User Story:** As an advanced user, I want the system to adjust my training based on how hard the sets feel, so that I can train optimally based on daily readiness.

#### Acceptance Criteria

1. WHERE RPE-Based Autoregulation is selected for an exercise, THE Progression_Engine SHALL require RPE values for all sets
2. THE Progression_Engine SHALL define a target RPE level per exercise
3. WHEN a lifter successfully completes all prescribed sets and repetitions, THE Progression_Engine SHALL adjust the next session's training weight based on the difference between target and actual RPE. Larger positive differences (target minus actual) SHALL result in larger weight increases, subject to configurable increment limits and available equipment. THE Progression_Engine SHALL maintain or reduce weight when actual RPE exceeds the target, according to the defined thresholds
4. WHEN actual RPE exceeds target RPE by at least 1.5 points across at least two sessions, THE Progression_Engine SHALL recommend reducing weight by 5%. WHEN the excess is at least 1 but less than 1.5 points, THE Progression_Engine SHALL recommend maintaining current load
5. THE Progression_Engine SHALL calculate RPE drift over the most recent 3 sessions
6. THE Progression_Engine SHALL output Structured_Reasoning including target RPE, actual RPE average, and drift direction
7. IF RPE data is missing for any set, THEN THE Progression_Engine SHALL not generate RPE-based recommendations for that session
8. THE Progression_Engine SHALL limit each increase to the lesser of twice the exercise-specific weight increment or 5% of the current working weight
9. THE Progression_Engine SHALL round increases down to an available equipment increment. IF no increment fits within the limit, THEN THE Progression_Engine SHALL recommend maintaining weight. Reductions SHALL round to the nearest equipment increment, with a minimum of one
10. IF the user misses prescribed working or back-off sets or reps in the latest session, THEN THE Progression_Engine SHALL not increase weight, regardless of RPE
11. THE Progression_Engine SHALL default to one qualifying top set, provided all prescribed working and back-off sets are completed, and allow required sets, back-off sets, and their reps to be configured per exercise
12. THE Progression_Engine SHALL measure actual RPE from working sets only, excluding warm-up and back-off sets
13. THE Progression_Engine SHALL allow all thresholds, increments, and limits to be configured per exercise, apply them deterministically, and include the values used in Structured_Reasoning

### Requirement 7: Step Loading Rule Implementation

**User Story:** As an advanced user, I want to hold weight constant for multiple sessions before increasing, so that I can fully adapt to each load increment.

#### Acceptance Criteria

1. WHERE Step Loading is selected for an exercise, THE Progression_Engine SHALL define a hold period of N sessions
2. WHEN the user completes all prescribed work at current weight for N consecutive sessions, THE Progression_Engine SHALL recommend increasing weight
3. WHILE within the hold period, THE Progression_Engine SHALL recommend maintaining current weight regardless of performance
4. THE Progression_Engine SHALL track session count at current weight per exercise
5. THE Progression_Engine SHALL output Structured_Reasoning showing current session count and hold period threshold
6. THE Progression_Engine SHALL reset session count when weight changes or prescribed work is missed
7. THE Progression_Engine SHALL default to one qualifying top set, provided all prescribed working and back-off sets are completed, and allow required sets, back-off sets, and their reps to be configured per exercise

### Requirement 8: Statistical Analysis Layer

**User Story:** As a user, I want the system to track trends in my training data, so that I can understand whether I'm progressing, stalling, or regressing.

#### Acceptance Criteria

1. THE Progression_Engine SHALL calculate rolling averages for weight, volume, and Estimated_1RM per exercise over configurable time windows
2. THE Progression_Engine SHALL detect trends using linear regression over the most recent 6 sessions
3. THE Progression_Engine SHALL classify trends as progressing, stalling, or regressing based on slope and statistical significance
4. THE Progression_Engine SHALL calculate Volume per session as sum of (sets × reps × weight) per exercise
5. THE Progression_Engine SHALL calculate Estimated_1RM using the Epley formula: weight × (1 + reps / 30)
6. THE Progression_Engine SHALL compute fatigue indicators including volume landmarks and RPE drift over a Training_Block
7. THE Progression_Engine SHALL aggregate metrics per Muscle_Group across exercises
8. THE Progression_Engine SHALL make all statistical metrics queryable via API endpoints

### Requirement 9: Recommendation Data Structure

**User Story:** As a developer, I want a standardized recommendation format, so that explanations can be consistently generated and displayed.

#### Acceptance Criteria

1. THE Progression_Engine SHALL output Recommendation objects containing recommendation text, trigger condition, evidence data points, and confidence level
2. THE Recommendation SHALL include the rule name that generated it
3. THE Recommendation SHALL include timestamps for all evidence data points
4. THE Recommendation SHALL include a confidence score from 0.0 to 1.0
5. THE Recommendation SHALL include the exercise identifier and current parameters
6. THE Recommendation SHALL be serializable to JSON for API transmission
7. THE Recommendation SHALL include a unique identifier for tracking user responses

### Requirement 10: Natural Language Explanation Generation

**User Story:** As a user, I want to understand why the system is recommending changes, so that I can trust the guidance and learn about training principles.

#### Acceptance Criteria

1. WHEN a Recommendation is generated, THE Explanation_Generator SHALL send Structured_Reasoning to the Claude API
2. THE Explanation_Generator SHALL use a coaching-style system prompt that produces conversational explanations
3. THE Explanation_Generator SHALL receive natural language text from Claude API and attach it to the Recommendation
4. THE Explanation_Generator SHALL support streaming responses via WebSocket or Server-Sent Events
5. IF the Claude API is unavailable, THEN THE Explanation_Generator SHALL format Structured_Reasoning as a readable card with labeled fields
6. THE Explanation_Generator SHALL complete within 2 seconds for 95% of requests
7. THE Explanation_Generator SHALL implement rate limiting with a queue for Claude API calls
8. THE Explanation_Generator SHALL cache explanations for identical Structured_Reasoning inputs for 24 hours

### Requirement 11: Recommendation Display and Interaction

**User Story:** As a user, I want to see my progression recommendations with clear explanations, so that I know what to do in my next workout.

#### Acceptance Criteria

1. THE Frontend SHALL display Recommendation cards on the dashboard with natural language explanations
2. THE Frontend SHALL allow users to expand any Recommendation to view Structured_Reasoning and raw evidence data
3. THE Frontend SHALL allow users to accept or override any Recommendation
4. WHEN a user overrides a Recommendation, THE Frontend SHALL prompt for a reason and log the override
5. THE Frontend SHALL display confidence level visually using color coding or progress indicators
6. THE Frontend SHALL group recommendations by exercise and sort by priority
7. THE Frontend SHALL show the rule name that generated each Recommendation

### Requirement 12: Per-Exercise Progression Visualization

**User Story:** As a user, I want to see charts of my progress over time, so that I can visualize my strength gains and identify patterns.

#### Acceptance Criteria

1. THE Frontend SHALL display a weight-over-time line chart per exercise using Recharts
2. THE Frontend SHALL display a volume-over-time line chart per exercise
3. THE Frontend SHALL display an Estimated_1RM trend line chart per exercise
4. THE Frontend SHALL allow users to select date ranges for chart display
5. THE Frontend SHALL overlay Recommendation events on charts as annotations
6. THE Frontend SHALL display RPE heatmaps when RPE data is available
7. THE Frontend SHALL support zooming and panning on all charts
8. THE Frontend SHALL display charts as the primary dashboard element, not supplementary

### Requirement 13: Session and Block Summary Visualization

**User Story:** As a user, I want to see summaries of my training sessions and blocks, so that I can understand my overall training load and intensity distribution.

#### Acceptance Criteria

1. THE Frontend SHALL display a session-level summary showing total Volume and average Intensity
2. THE Frontend SHALL display an RPE heatmap across exercises for each session
3. THE Frontend SHALL display a Training_Block overview showing Volume and Intensity distribution over time
4. THE Frontend SHALL calculate and display total sets, reps, and tonnage per session
5. THE Frontend SHALL display Muscle_Group distribution charts showing work per muscle group
6. THE Frontend SHALL allow users to compare Training_Block metrics across multiple blocks

### Requirement 14: RESTful API Design

**User Story:** As a developer, I want a well-structured API, so that the frontend can efficiently communicate with the backend.

#### Acceptance Criteria

1. THE Backend SHALL implement a versioned RESTful API with /v1 prefix
2. THE Backend SHALL provide endpoint groups: /workouts, /progression, /explanations, /users
3. THE Backend SHALL implement GET /v1/progression/{exercise_id} returning current Recommendation with full reasoning chain
4. THE Backend SHALL implement POST /v1/workouts/sessions for creating new sessions
5. THE Backend SHALL implement GET /v1/workouts/sessions with pagination and filtering by date range
6. THE Backend SHALL implement GET /v1/workouts/exercises returning exercise list with aliases
7. THE Backend SHALL implement POST /v1/explanations/generate for on-demand explanation generation
8. THE Backend SHALL return standardized error responses with status codes and error messages
9. THE Backend SHALL implement request validation using Pydantic models
10. THE Backend SHALL complete progression recommendation requests within 200ms for 95% of requests

### Requirement 15: Data Export Functionality

**User Story:** As a user, I want to export my workout data, so that I can back it up or analyze it in external tools.

#### Acceptance Criteria

1. THE Backend SHALL provide GET /v1/users/export endpoint returning all user workout data
2. THE Backend SHALL support JSON export format with complete hierarchical structure
3. THE Backend SHALL support CSV export format with flattened set-level data
4. WHEN a user requests export, THE Backend SHALL include all sessions, exercises, sets, and metadata
5. THE Backend SHALL include timestamps and soft-deleted records in exports
6. THE Backend SHALL stream large exports to avoid memory issues
7. THE Backend SHALL complete export generation within 10 seconds for users with up to 1000 sessions

### Requirement 16: Mobile Responsiveness

**User Story:** As a user, I want to use the application on my phone at the gym, so that I can log workouts and view recommendations without a laptop.

#### Acceptance Criteria

1. THE Frontend SHALL render correctly on screen widths from 320px to 1920px
2. THE Frontend SHALL use responsive breakpoints for mobile, tablet, and desktop layouts
3. THE Frontend SHALL optimize touch targets to minimum 44×44 pixels on mobile devices
4. THE Frontend SHALL display charts with touch-friendly zoom and pan gestures
5. THE Frontend SHALL prioritize workout logging interface for mobile layout
6. THE Frontend SHALL load and render initial view within 3 seconds on 4G mobile connections

### Requirement 17: Progression Rule Unit Testing

**User Story:** As a developer, I want comprehensive unit tests for progression rules, so that I can verify correctness and prevent regressions.

#### Acceptance Criteria

1. THE Progression_Engine SHALL have unit tests for each Rule with deterministic inputs and expected outputs
2. THE Progression_Engine SHALL have tests covering edge cases including missing data, incomplete sets, and boundary conditions
3. THE Progression_Engine SHALL have tests verifying Structured_Reasoning output format
4. THE Progression_Engine SHALL have tests for statistical analysis functions with known datasets
5. THE Progression_Engine SHALL achieve minimum 90% code coverage for rule implementations
6. THE Progression_Engine SHALL have integration tests verifying rule selection logic

### Requirement 18: Graceful Degradation for External Services

**User Story:** As a user, I want the system to remain functional even when external services are unavailable, so that I can always log workouts and view basic recommendations.

#### Acceptance Criteria

1. IF the Claude API is unavailable, THEN THE Explanation_Generator SHALL display formatted Structured_Reasoning instead of natural language
2. IF the Claude API returns an error, THEN THE Explanation_Generator SHALL log the error and fall back to structured display
3. THE System SHALL allow workout logging and progression calculation without Claude API dependency
4. THE Backend SHALL implement circuit breaker pattern for Claude API calls with automatic recovery
5. THE Frontend SHALL display a status indicator when operating in degraded mode
6. THE System SHALL queue explanation generation requests during Claude API outages and process when service recovers

### Requirement 19: Exercise Management and Aliases

**User Story:** As a user, I want to use common exercise names that I'm familiar with, so that I don't have to learn a specific naming convention.

#### Acceptance Criteria

1. THE Database SHALL store canonical exercise names with unique identifiers
2. THE Database SHALL store Exercise_Alias mappings linking alternative names to canonical exercises
3. WHEN a user searches for an exercise, THE Backend SHALL match against both canonical names and aliases
4. THE Backend SHALL return canonical exercise identifier regardless of which alias was used
5. THE System SHALL include common aliases for standard exercises in the initial database seed
6. THE System SHALL allow users to add custom aliases for their preferred terminology
7. THE System SHALL prevent duplicate canonical exercise names per user

### Requirement 20: Training Program and Block Structure

**User Story:** As a user, I want to organize my sessions into training blocks and programs, so that I can structure my training over time and analyze performance by phase.

#### Acceptance Criteria

1. THE System SHALL allow users to create Program records with name and description
2. THE System SHALL allow users to create Training_Block records within programs with start date, end date, and goals
3. THE System SHALL associate each Session with a Training_Block
4. THE System SHALL allow users to view sessions grouped by Training_Block
5. THE System SHALL calculate aggregate statistics per Training_Block including total volume, average intensity, and session count
6. THE System SHALL allow users to compare metrics across Training_Blocks within the same Program
7. THE System SHALL support overlapping Training_Blocks for different exercise groups

### Requirement 21: Configuration Parser and Pretty Printer

**User Story:** As a developer, I want to parse and serialize progression rule configurations, so that users can save and load their training preferences.

#### Acceptance Criteria

1. WHEN a valid rule configuration file is provided, THE Configuration_Parser SHALL parse it into a Rule_Configuration object
2. WHEN an invalid configuration file is provided, THE Configuration_Parser SHALL return a descriptive error with line number
3. THE Configuration_Pretty_Printer SHALL format Rule_Configuration objects back into valid configuration files
4. FOR ALL valid Rule_Configuration objects, parsing then printing then parsing SHALL produce an equivalent object
5. THE Configuration_Parser SHALL validate all required fields and data types
6. THE Configuration_Parser SHALL support YAML and JSON formats
7. THE System SHALL store user rule configurations in the Database as JSONB

### Requirement 22: Security and Data Privacy

**User Story:** As a user, I want my workout data to be secure and private, so that I can trust the system with my personal training information.

#### Acceptance Criteria

1. THE Backend SHALL implement JWT-based authentication with token expiration
2. THE Backend SHALL enforce authorization checks ensuring users can only access their own data
3. THE Backend SHALL use HTTPS for all client-server communication in production
4. THE Database SHALL encrypt sensitive user data at rest
5. THE Backend SHALL implement rate limiting per user to prevent abuse
6. THE Backend SHALL sanitize all user inputs to prevent SQL injection and XSS attacks
7. THE System SHALL not share user data with third parties except Claude API for explanation generation
8. THE Backend SHALL log all authentication attempts and data access for security auditing

### Requirement 23: Performance and Scalability

**User Story:** As a user, I want the system to respond quickly even as my workout history grows, so that I can efficiently log workouts and view recommendations.

#### Acceptance Criteria

1. THE Backend SHALL respond to progression recommendation requests within 200ms for 95% of requests
2. THE Backend SHALL respond to workout logging requests within 500ms for 95% of requests
3. THE Backend SHALL support pagination for all list endpoints with configurable page size
4. THE Database SHALL use indexes to optimize time-series queries for users with up to 5000 sessions
5. THE Frontend SHALL implement lazy loading for charts and historical data
6. THE Backend SHALL implement caching for frequently accessed data with appropriate TTL values
7. THE System SHALL support at least 100 concurrent users without performance degradation

### Requirement 24: Error Handling and Logging

**User Story:** As a developer, I want comprehensive error handling and logging, so that I can diagnose issues and maintain system reliability.

#### Acceptance Criteria

1. THE Backend SHALL log all errors with timestamp, user context, and stack trace
2. THE Backend SHALL return user-friendly error messages without exposing internal implementation details
3. THE Backend SHALL implement structured logging with log levels: DEBUG, INFO, WARNING, ERROR, CRITICAL
4. THE Frontend SHALL display error messages to users with actionable guidance
5. THE Backend SHALL log all Claude API requests and responses for debugging
6. THE Backend SHALL implement health check endpoints for monitoring
7. THE System SHALL send alerts for critical errors affecting multiple users

### Requirement 25: Initial Data Seeding

**User Story:** As a new user, I want the system to include common exercises and sensible defaults, so that I can start logging workouts immediately without extensive setup.

#### Acceptance Criteria

1. THE Database SHALL include seed data for common barbell exercises with canonical names
2. THE Database SHALL include Exercise_Alias mappings for common variations
3. THE Database SHALL include Muscle_Group tags for all seeded exercises
4. THE Database SHALL include default progression rule configurations for beginner, intermediate, and advanced experience levels
5. THE System SHALL assign default progression rules based on user experience level during registration
6. THE Database SHALL include example Training_Block templates for common program structures

