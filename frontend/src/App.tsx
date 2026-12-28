import { useEffect, useState } from 'react';
import AuthForm from './components/AuthForm';
import ProfileForm from './components/ProfileForm';
import BlockOverview from './components/BlockOverview';
import ProgressChart from './components/ProgressChart';
import RecommendationCard from './components/RecommendationCard';
import RuleSettingsForm from './components/RuleSettingsForm';
import SessionSummary from './components/SessionSummary';
import WorkoutLogger from './components/WorkoutLogger';
import { clearToken, getActiveBlock, getExercises, getRecommendation, getSession, getSessions, getToken } from './api/client';
import type { ExerciseResponse, Recommendation, SessionListResponse, SessionResponse } from './types';

type Tab = 'log' | 'progress' | 'recommend' | 'history' | 'profile';

const TABS: { id: Tab; label: string }[] = [
  { id: 'log', label: 'Log Workout' },
  { id: 'progress', label: 'Progress' },
  { id: 'recommend', label: 'Recommendation' },
  { id: 'history', label: 'History' },
  { id: 'profile', label: 'Profile' },
];

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => getToken() !== null);
  const [activeBlockId, setActiveBlockId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('log');

  const [exercises, setExercises] = useState<ExerciseResponse[]>([]);
  const [selectedExerciseId, setSelectedExerciseId] = useState<string>('');

  const [sessions, setSessions] = useState<SessionListResponse[]>([]);
  const [expandedSession, setExpandedSession] = useState<SessionResponse | null>(null);

  const [recommendation, setRecommendation] = useState<Recommendation | null>(null);
  const [recLoading, setRecLoading] = useState(false);
  const [recError, setRecError] = useState<string | null>(null);
  // Bumped when the exercise's rule changes, to fetch a new recommendation
  const [ruleVersion, setRuleVersion] = useState(0);

  // Load exercises and active block once authenticated
  useEffect(() => {
    if (!authenticated) return;
    getExercises().then((exs) => {
      setExercises(exs);
      if (exs.length > 0) setSelectedExerciseId(exs[0].id);
    });
    getActiveBlock().then((block) => setActiveBlockId(block.id));
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated || tab !== 'history') return;
    getSessions().then(setSessions).catch(() => {});
  }, [authenticated, tab]);

  useEffect(() => {
    if (!authenticated || tab !== 'recommend' || !selectedExerciseId) return;
    setRecLoading(true);
    setRecError(null);
    setRecommendation(null);
    getRecommendation(selectedExerciseId)
      .then(setRecommendation)
      .catch(() => setRecError('Could not load recommendation. Make sure you have logged sessions for this exercise.'))
      .finally(() => setRecLoading(false));
  }, [authenticated, tab, selectedExerciseId, ruleVersion]);

  // Auth wall — rendered after all hooks
  if (!authenticated) {
    return <AuthForm onAuthenticated={() => setAuthenticated(true)} />;
  }

  async function handleExpandSession(sessionId: string) {
    if (expandedSession?.id === sessionId) {
      setExpandedSession(null);
      return;
    }
    const full = await getSession(sessionId);
    setExpandedSession(full);
  }

  function handleLogout() {
    clearToken();
    setActiveBlockId(null);
    setAuthenticated(false);
  }

  const selectedExercise = exercises.find((e) => e.id === selectedExerciseId);

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-2xl mx-auto px-4 py-3 flex items-center justify-between">
          <h1 className="text-base font-bold text-indigo-700 tracking-tight">
            Progression Engine
          </h1>
          <div className="flex items-center gap-2">
            <nav className="flex gap-1">
              {TABS.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTab(t.id)}
                  className={`text-xs px-3 py-1.5 rounded-lg font-medium transition-colors ${
                    tab === t.id
                      ? 'bg-indigo-600 text-white'
                      : 'text-gray-500 hover:text-gray-800 hover:bg-gray-100'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </nav>
            <button
              onClick={handleLogout}
              className="text-xs text-gray-400 hover:text-gray-600 px-2 py-1.5 rounded-lg hover:bg-gray-100 transition-colors"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-2xl mx-auto px-4 py-6">

        {/* LOG TAB */}
        {tab === 'log' && activeBlockId && (
          <WorkoutLogger
            trainingBlockId={activeBlockId}
            onSessionSaved={() => {
              setSessions([]);
              setTab('history');
            }}
          />
        )}

        {/* PROGRESS TAB */}
        {tab === 'progress' && (
          <div className="space-y-4">
            <ExercisePicker
              exercises={exercises}
              selected={selectedExerciseId}
              onChange={setSelectedExerciseId}
            />
            {selectedExerciseId && (
              <ProgressChart
                exerciseId={selectedExerciseId}
                exerciseName={selectedExercise?.canonical_name}
              />
            )}
          </div>
        )}

        {/* RECOMMENDATION TAB */}
        {tab === 'recommend' && (
          <div className="space-y-4">
            <ExercisePicker
              exercises={exercises}
              selected={selectedExerciseId}
              onChange={(id) => {
                setSelectedExerciseId(id);
                setRecommendation(null);
              }}
            />

            {selectedExerciseId && (
              <RuleSettingsForm
                key={selectedExerciseId}
                exerciseId={selectedExerciseId}
                onSaved={() => setRuleVersion((v) => v + 1)}
              />
            )}

            {recLoading && (
              <div className="text-center py-12 text-gray-400 text-sm">
                Generating recommendation…
              </div>
            )}

            {recError && (
              <div className="text-center py-8 text-red-500 text-sm">{recError}</div>
            )}

            {recommendation && (
              <RecommendationCard
                recommendation={recommendation}
                onAccept={() => alert('Recommendation accepted!')}
                onOverride={(reason) => alert(`Override recorded: "${reason}"`)}
                onRegenerate={async () => {
                  const fresh = await getRecommendation(selectedExerciseId);
                  setRecommendation(fresh);
                }}
              />
            )}
          </div>
        )}

        {/* PROFILE TAB */}
        {tab === 'profile' && <ProfileForm />}

        {/* HISTORY TAB */}
        {tab === 'history' && (
          <div className="space-y-4">
            <BlockOverview sessions={sessions} />

            <h2 className="text-base font-semibold text-gray-700 pt-2">Sessions</h2>

            {sessions.length === 0 && (
              <p className="text-sm text-gray-400 text-center py-8">
                No sessions yet. Log your first workout!
              </p>
            )}

            {sessions.map((s) => (
              <div key={s.id}>
                <button
                  onClick={() => handleExpandSession(s.id)}
                  className="w-full text-left border border-gray-200 rounded-xl px-4 py-3 bg-white hover:bg-gray-50 transition-colors"
                >
                  <div className="flex justify-between items-center">
                    <span className="text-sm font-medium text-gray-800">
                      {new Date(s.date).toLocaleDateString(undefined, {
                        weekday: 'short', month: 'short', day: 'numeric',
                      })}
                    </span>
                    <span className="text-xs text-gray-400">
                      {s.exercise_count} exercise{s.exercise_count !== 1 ? 's' : ''}
                    </span>
                  </div>
                  {s.notes && (
                    <p className="text-xs text-gray-400 mt-0.5 truncate">{s.notes}</p>
                  )}
                </button>

                {expandedSession?.id === s.id && (
                  <div className="mt-2">
                    <SessionSummary session={expandedSession} />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

function ExercisePicker({
  exercises,
  selected,
  onChange,
}: {
  exercises: ExerciseResponse[];
  selected: string;
  onChange: (id: string) => void;
}) {
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">Exercise</label>
      <select
        value={selected}
        onChange={(e) => onChange(e.target.value)}
        className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
      >
        {exercises.map((ex) => (
          <option key={ex.id} value={ex.id}>
            {ex.canonical_name} ({ex.muscle_group})
          </option>
        ))}
      </select>
    </div>
  );
}
