// ---------------------------------------------------------------------------
// Workout types — mirror backend app/schemas/workout.py
// ---------------------------------------------------------------------------

export interface SetResponse {
  id: string;
  set_number: number;
  weight: number;
  reps: number;
  rpe: number | null;
  rir: number | null;
}

export interface ExerciseEntryResponse {
  id: string;
  exercise_id: string;
  order_index: number;
  sets: SetResponse[];
}

export interface SessionResponse {
  id: string;
  training_block_id: string;
  user_id: string;
  date: string;
  notes: string | null;
  exercise_entries: ExerciseEntryResponse[];
  created_at: string;
}

export interface SessionListResponse {
  id: string;
  date: string;
  notes: string | null;
  exercise_count: number;
  created_at: string;
}

export interface ExerciseResponse {
  id: string;
  canonical_name: string;
  muscle_group: string;
  aliases: string[];
}

export interface ExerciseHistoryPoint {
  date: string;
  weight: number;
  volume: number;
  estimated_1rm: number;
}

// ---------------------------------------------------------------------------
// Create payloads — mirror backend app/schemas/workout.py Create models
// ---------------------------------------------------------------------------

export interface SetCreate {
  set_number: number;
  weight: number;
  reps: number;
  rpe?: number;
  rir?: number;
}

export interface ExerciseEntryCreate {
  exercise_id: string;
  order_index: number;
  sets: SetCreate[];
}

export interface SessionCreate {
  training_block_id: string;
  date: string; // ISO datetime string
  exercises: ExerciseEntryCreate[];
  notes?: string;
}

// ---------------------------------------------------------------------------
// Photo parse types — mirror backend app/schemas/photo_parse.py
// A draft is NOT a session. The user must review it, then we convert it
// into SessionCreate and POST /v1/workouts/sessions like a typed log.
// ---------------------------------------------------------------------------

export interface DraftSetParse {
  set_number: number;
  weight: number | null;
  reps: number | null;
  rpe: number | null;
  confidence: number;
}

export interface DraftExerciseParse {
  raw_text: string;
  matched_exercise_id: string | null;
  match_confidence: number;
  order_index: number;
  sets: DraftSetParse[];
  warnings: string[];
}

export interface PhotoParseDraft {
  exercises: DraftExerciseParse[];
  notes: string | null;
  overall_confidence: number;
  parse_warnings: string[];
  degraded: boolean;
}

export interface PhotoParseResponse {
  draft: PhotoParseDraft;
}

// ---------------------------------------------------------------------------
// Progression types — mirror backend app/schemas/progression.py
// ---------------------------------------------------------------------------

export interface EvidencePoint {
  session_id: string;
  date: string;
  weight: number;
  reps: number;
  rpe: number | null;
  set_number: number;
}

export interface Recommendation {
  id: string;
  exercise_id: string;
  user_id: string;
  recommendation_text: string;
  trigger_condition: string;
  evidence_data_points: EvidencePoint[];
  confidence: number;
  rule_name: string;
  natural_language_explanation: string;
  created_at: string;
}

// Per-exercise rule settings. Omitted fields use the backend defaults.

export interface LinearProgressionConfig {
  rule_name: 'linear';
  weight_increment?: number;
  required_sets?: number; // default 3
  required_reps?: number; // default 5
}

export interface DoubleProgressionConfig {
  rule_name: 'double_progression';
  min_reps?: number;
  max_reps?: number;
  weight_increment?: number;
}

export interface RPEBasedConfig {
  rule_name: 'rpe_based';
  target_rpe?: number;
  weight_increment?: number; // weight added per RPE point below target
  session_window?: number;
  required_sets?: number; // top sets, default 1
  required_reps?: number;
  backoff_sets?: number;
  backoff_reps?: number | null; // null = required_reps
  equipment_increment?: number; // smallest loadable change, default 5
  max_increase_multiplier?: number; // × weight_increment, default 2
  max_increase_percent?: number; // % of current weight, default 5
  reduction_percent?: number; // % of current weight, default 5
  drift_threshold?: number;
  reduce_threshold?: number;
  min_sessions_to_reduce?: number;
}

export interface StepLoadingConfig {
  rule_name: 'step_loading';
  hold_sessions?: number;
  weight_increment?: number;
  required_sets?: number; // top sets, default 1
  required_reps?: number;
  backoff_sets?: number;
  backoff_reps?: number | null; // null = required_reps
}

export type RuleConfiguration =
  | LinearProgressionConfig
  | DoubleProgressionConfig
  | RPEBasedConfig
  | StepLoadingConfig;

export type RuleName = RuleConfiguration['rule_name'];

export interface RuleSettings {
  exercise_id: string;
  config: RuleConfiguration; // only the settings the user has set
  defaults: Record<RuleName, Record<string, number | null>>;
  profile_adjustments: Record<string, number>; // settings the user's profile changes
}

// ---------------------------------------------------------------------------
// Explanation types — mirror backend app/api/v1/endpoints/explanations.py
// ---------------------------------------------------------------------------

export interface GenerateExplanationResponse {
  explanation: string;
  is_fallback: boolean;
}
