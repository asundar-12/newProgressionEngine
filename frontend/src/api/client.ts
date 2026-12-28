import axios from 'axios';
import type {
  ExerciseHistoryPoint,
  ExerciseResponse,
  GenerateExplanationResponse,
  PhotoParseDraft,
  PhotoParseResponse,
  Recommendation,
  RuleConfiguration,
  RuleSettings,
  SessionCreate,
  SessionListResponse,
  SessionResponse,
} from '../types';

const api = axios.create({
  baseURL: '/v1',
});

// ---------------------------------------------------------------------------
// Token storage
// ---------------------------------------------------------------------------

const TOKEN_KEY = 'pe_access_token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

// Attach Bearer token to every request if one is stored
api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export async function register(email: string, password: string): Promise<string> {
  const res = await api.post<{ access_token: string }>('/auth/register', { email, password });
  setToken(res.data.access_token);
  return res.data.access_token;
}

export async function login(email: string, password: string): Promise<string> {
  const res = await api.post<{ access_token: string }>('/auth/login', { email, password });
  setToken(res.data.access_token);
  return res.data.access_token;
}

// ---------------------------------------------------------------------------
// Workouts
// ---------------------------------------------------------------------------

export async function getActiveBlock(): Promise<{ id: string; name: string }> {
  const res = await api.get<{ id: string; name: string }>('/workouts/active-block');
  return res.data;
}

export async function createSession(data: SessionCreate): Promise<SessionResponse> {
  const res = await api.post<SessionResponse>('/workouts/sessions', data);
  return res.data;
}

export async function parseWorkoutPhoto(file: File): Promise<PhotoParseDraft> {
  // FormData is how browsers send files. The field name MUST be "file"
  // because the FastAPI endpoint is: file: UploadFile = File(...)
  // Do not set Content-Type yourself — the browser adds the multipart
  // boundary string Axios needs. Setting it manually often breaks the upload.
  const form = new FormData();
  form.append('file', file);
  const res = await api.post<PhotoParseResponse>('/workouts/sessions/photo', form);
  return res.data.draft;
}

export async function getSessions(skip = 0, limit = 20): Promise<SessionListResponse[]> {
  const res = await api.get<SessionListResponse[]>('/workouts/sessions', {
    params: { skip, limit },
  });
  return res.data;
}

export async function getSession(sessionId: string): Promise<SessionResponse> {
  const res = await api.get<SessionResponse>(`/workouts/sessions/${sessionId}`);
  return res.data;
}

export async function getExercises(search?: string): Promise<ExerciseResponse[]> {
  const res = await api.get<ExerciseResponse[]>('/workouts/exercises', {
    params: search ? { search } : {},
  });
  return res.data;
}

export async function getExerciseHistory(
  exerciseId: string,
  startDate?: string,
  endDate?: string,
): Promise<ExerciseHistoryPoint[]> {
  const res = await api.get<ExerciseHistoryPoint[]>(
    `/workouts/exercises/${exerciseId}/history`,
    {
      params: {
        ...(startDate && { start_date: startDate }),
        ...(endDate && { end_date: endDate }),
      },
    },
  );
  return res.data;
}

// ---------------------------------------------------------------------------
// Progression
// ---------------------------------------------------------------------------

export async function getRecommendation(exerciseId: string): Promise<Recommendation> {
  const res = await api.get<Recommendation>(`/progression/${exerciseId}`);
  return res.data;
}

export async function getRuleSettings(exerciseId: string): Promise<RuleSettings> {
  const res = await api.get<RuleSettings>(`/progression/${exerciseId}/rule`);
  return res.data;
}

export async function saveRuleConfig(exerciseId: string, config: RuleConfiguration): Promise<RuleSettings> {
  const res = await api.put<RuleSettings>(`/progression/${exerciseId}/rule`, config);
  return res.data;
}

// ---------------------------------------------------------------------------
// User profile
// ---------------------------------------------------------------------------

export interface UserProfileData {
  experience_level: string;
  unit_system: string;
  age: number | null;
  sex: string | null;
  body_weight_kg: number | null;
  training_frequency_per_week: number | null;
  primary_goal: string | null;
}

export async function getProfile(): Promise<UserProfileData> {
  const res = await api.get<UserProfileData>('/users/profile');
  return res.data;
}

export async function updateProfile(data: Partial<UserProfileData>): Promise<UserProfileData> {
  const res = await api.put<UserProfileData>('/users/profile', data);
  return res.data;
}

// ---------------------------------------------------------------------------
// Explanations
// ---------------------------------------------------------------------------

export async function generateExplanation(
  structuredReasoning: Record<string, unknown>,
): Promise<GenerateExplanationResponse> {
  const res = await api.post<GenerateExplanationResponse>('/explanations/generate', {
    structured_reasoning: structuredReasoning,
  });
  return res.data;
}
