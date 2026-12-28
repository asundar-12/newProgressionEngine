import { useEffect, useRef, useState } from 'react';
import { createSession, getExercises, parseWorkoutPhoto } from '../api/client';
import type {
  ExerciseEntryCreate,
  ExerciseResponse,
  PhotoParseDraft,
  SetCreate,
} from '../types';

interface Props {
  trainingBlockId: string;
  onSessionSaved: (sessionId: string) => void;
}

// One entry in the draft workout: one exercise + its sets.
// exercise_id is '' when a photo match failed — the user must pick before save.
interface EntryDraft {
  exercise_id: string;
  order_index: number;
  sets: SetCreate[];
  raw_text?: string;
  warnings?: string[];
}

function draftToEntries(draft: PhotoParseDraft): EntryDraft[] {
  // Convert the vision draft into the SAME shape the typed logger already uses.
  // Missing weight/reps become 0 so the existing save validation can catch them.
  return draft.exercises.map((ex) => ({
    exercise_id: ex.matched_exercise_id ?? '',
    order_index: ex.order_index,
    raw_text: ex.raw_text,
    warnings: ex.warnings,
    sets: ex.sets.map((s) => ({
      set_number: s.set_number,
      weight: s.weight ?? 0,
      reps: s.reps ?? 0,
      rpe: s.rpe ?? undefined,
    })),
  }));
}

// Returns a blank set template for set number 1
const emptySet = (): SetCreate => ({ set_number: 1, weight: 0, reps: 0 });

export default function WorkoutLogger({ trainingBlockId, onSessionSaved }: Props) {
  const [exercises, setExercises] = useState<ExerciseResponse[]>([]);
  // Full catalogue (unfiltered) — used to resolve names and to pick unmatched photo exercises.
  const [catalogue, setCatalogue] = useState<ExerciseResponse[]>([]);
  const [search, setSearch] = useState('');
  const [entries, setEntries] = useState<EntryDraft[]>([]);
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDropdown, setShowDropdown] = useState(false);
  const [parsingPhoto, setParsingPhoto] = useState(false);
  const [photoMeta, setPhotoMeta] = useState<{
    overall_confidence: number;
    parse_warnings: string[];
    degraded: boolean;
  } | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getExercises().then(setCatalogue).catch(() => {});
  }, []);

  // Re-fetch exercises whenever the search string changes.
  // `search || undefined` passes undefined (no filter) when the box is empty.
  useEffect(() => {
    getExercises(search || undefined).then(setExercises).catch(() => {});
  }, [search]);

  // Append a new exercise entry to the draft, defaulting to one blank set.
  // Bail early if this exercise is already in the session.
  function addExercise(exerciseId: string) {
    if (entries.some((e) => e.exercise_id === exerciseId)) return;
    setEntries((prev) => [
      ...prev,
      { exercise_id: exerciseId, order_index: prev.length, sets: [emptySet()] },
    ]);
    setSearch('');
  }

  // Append a blank set to a specific exercise entry.
  // set_number = current length + 1 so numbering stays sequential.
  function addSet(entryIndex: number) {
    setEntries((prev) =>
      prev.map((e, i) =>
        i === entryIndex
          ? { ...e, sets: [...e.sets, { ...emptySet(), set_number: e.sets.length + 1 }] }
          : e,
      ),
    );
  }

  // Remove a set by index, then renumber the remaining sets (1, 2, 3…).
  function removeSet(entryIndex: number, setIndex: number) {
    setEntries((prev) =>
      prev.map((e, i) => {
        if (i !== entryIndex) return e;
        const updated = e.sets
          .filter((_, si) => si !== setIndex)
          .map((s, si) => ({ ...s, set_number: si + 1 }));
        return { ...e, sets: updated };
      }),
    );
  }

  // Remove an exercise entry and fix order_index values on remaining entries.
  function removeExercise(entryIndex: number) {
    setEntries((prev) =>
      prev
        .filter((_, i) => i !== entryIndex)
        .map((e, i) => ({ ...e, order_index: i })),
    );
  }

  // Update a single field on a specific set.
  // `[field]` is a computed property name — the bracket lets us use a variable as a key.
  // Empty string → undefined so optional fields (rpe) are omitted rather than set to NaN.
  function updateSet(entryIndex: number, setIndex: number, field: keyof SetCreate, raw: string) {
    const value = raw === '' ? undefined : Number(raw);
    setEntries((prev) =>
      prev.map((e, i) =>
        i !== entryIndex
          ? e
          : {
              ...e,
              sets: e.sets.map((s, si) =>
                si === setIndex ? { ...s, [field]: value } : s,
              ),
            },
      ),
    );
  }

  function assignExercise(entryIndex: number, exerciseId: string) {
    setEntries((prev) =>
      prev.map((e, i) => (i === entryIndex ? { ...e, exercise_id: exerciseId } : e)),
    );
  }

  async function handlePhotoSelected(file: File | undefined) {
    if (!file) return;
    setError(null);
    setParsingPhoto(true);
    try {
      const draft = await parseWorkoutPhoto(file);
      setEntries(draftToEntries(draft));
      if (draft.notes) setNotes(draft.notes);
      setPhotoMeta({
        overall_confidence: draft.overall_confidence,
        parse_warnings: draft.parse_warnings,
        degraded: draft.degraded,
      });
    } catch {
      setError('Could not read that photo. Try a clearer image, or log the sets by hand.');
    } finally {
      setParsingPhoto(false);
      if (photoInputRef.current) photoInputRef.current.value = '';
    }
  }

  // Validate locally, then POST to the backend. On success, notify the parent
  // and clear the draft so the user can start a new session.
  async function saveSession() {
    setError(null);

    if (entries.length === 0) {
      setError('Add at least one exercise before saving.');
      return;
    }
    if (entries.some((e) => !e.exercise_id)) {
      setError('Choose an exercise for every photo row that says “not matched”.');
      return;
    }
    for (const entry of entries) {
      for (const set of entry.sets) {
        if (!set.weight || set.weight <= 0) {
          setError('All sets must have a weight greater than 0.');
          return;
        }
        if (!set.reps || set.reps < 1) {
          setError('All sets must have at least 1 rep.');
          return;
        }
      }
    }

    setSaving(true);
    try {
      const payload = {
        training_block_id: trainingBlockId,
        date: new Date().toISOString(),
        notes: notes || undefined,
        exercises: entries as ExerciseEntryCreate[],
      };
      const session = await createSession(payload);
      onSessionSaved(session.id);
      // Reset draft
      setEntries([]);
      setNotes('');
      setPhotoMeta(null);
    } catch {
      setError('Failed to save session. Please try again.');
    } finally {
      // Always runs — clears the saving spinner whether success or failure
      setSaving(false);
    }
  }

  // Helper: look up the canonical name for an exercise by ID
  const exerciseName = (id: string) =>
    catalogue.find((e) => e.id === id)?.canonical_name
    ?? exercises.find((e) => e.id === id)?.canonical_name
    ?? id;

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold text-gray-900">Log Workout</h2>

      {/* Hidden file input. capture="environment" prefers the rear camera on phones. */}
      <input
        ref={photoInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        capture="environment"
        className="hidden"
        onChange={(e) => handlePhotoSelected(e.target.files?.[0])}
      />

      <button
        type="button"
        onClick={() => photoInputRef.current?.click()}
        disabled={parsingPhoto}
        className="w-full border border-dashed border-indigo-300 bg-indigo-50 hover:bg-indigo-100 disabled:opacity-50 text-indigo-700 text-sm font-medium py-3 rounded-xl transition-colors"
      >
        {parsingPhoto ? 'Reading photo…' : 'Upload a workout photo'}
      </button>

      {photoMeta && (
        <div
          className={`text-sm rounded-lg px-3 py-2 ${
            photoMeta.degraded
              ? 'bg-yellow-50 text-yellow-800'
              : 'bg-gray-50 text-gray-600'
          }`}
        >
          {photoMeta.degraded ? (
            <p>Photo parsing is temporarily unavailable. Log this session by hand.</p>
          ) : (
            <p>
              Photo draft — {Math.round(photoMeta.overall_confidence * 100)}% confidence.
              Check every set before saving; nothing is stored until you hit Save Session.
            </p>
          )}
          {photoMeta.parse_warnings.map((w) => (
            <p key={w} className="mt-1 text-xs">{w}</p>
          ))}
        </div>
      )}

      {/* Exercise search — shows a dropdown list filtered by the typed text */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Add Exercise
        </label>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onFocus={() => setShowDropdown(true)}
          onBlur={() => setTimeout(() => setShowDropdown(false), 150)}
          placeholder="Search by name or alias…"
          className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        {/* Show dropdown when focused (with or without search text) */}
        {showDropdown && (
          <ul className="mt-1 border border-gray-200 rounded-lg divide-y bg-white shadow-sm max-h-48 overflow-y-auto">
            {exercises.slice(0, 8).map((ex) => (
              <li key={ex.id}>
                <button
                  onClick={() => addExercise(ex.id)}
                  className="w-full text-left px-3 py-2 text-sm hover:bg-indigo-50 transition-colors"
                >
                  <span className="font-medium">{ex.canonical_name}</span>
                  <span className="text-gray-400 ml-2 text-xs">{ex.muscle_group}</span>
                </button>
              </li>
            ))}
            {exercises.length === 0 && (
              <li className="px-3 py-2 text-sm text-gray-400">No exercises found.</li>
            )}
          </ul>
        )}
      </div>

      {/* Prompt when no exercises added yet */}
      {entries.length === 0 && (
        <p className="text-sm text-gray-400 text-center py-4">
          Upload a photo of your log, or search above to add exercises by hand.
        </p>
      )}

      {/* One card per exercise entry in the draft */}
      {entries.map((entry, ei) => (
        <div
          key={entry.exercise_id}
          className="border border-gray-200 rounded-xl p-4 space-y-3 bg-white"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              {entry.exercise_id ? (
                <h3 className="font-semibold text-gray-800">{exerciseName(entry.exercise_id)}</h3>
              ) : (
                <select
                  value=""
                  onChange={(e) => assignExercise(ei, e.target.value)}
                  className="w-full border border-orange-300 rounded-lg px-2 py-1.5 text-sm bg-orange-50 focus:outline-none focus:ring-2 focus:ring-orange-400"
                >
                  <option value="">Choose exercise (photo said: {entry.raw_text || 'unknown'})</option>
                  {catalogue.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.canonical_name} ({ex.muscle_group})
                    </option>
                  ))}
                </select>
              )}
              {entry.raw_text && entry.exercise_id && (
                <p className="text-xs text-gray-400 mt-0.5">Photo said: {entry.raw_text}</p>
              )}
              {entry.warnings && entry.warnings.length > 0 && (
                <p className="text-xs text-orange-600 mt-0.5">{entry.warnings.join(' · ')}</p>
              )}
            </div>
            <button
              onClick={() => removeExercise(ei)}
              className="text-xs text-red-500 hover:text-red-700 shrink-0"
            >
              Remove
            </button>
          </div>

          {/* Column headers */}
          <div className="grid grid-cols-4 gap-2 text-xs font-medium text-gray-500 uppercase px-1">
            <span>Set</span>
            <span>Weight</span>
            <span>Reps</span>
            <span>RPE</span>
          </div>

          {/* One row per set */}
          {entry.sets.map((set, si) => (
            <div key={si} className="grid grid-cols-4 gap-2 items-center">
              <span className="text-sm text-gray-600 px-1">{set.set_number}</span>
              <input
                type="number"
                min="0"
                step="0.5"
                value={set.weight || ''}
                onChange={(e) => updateSet(ei, si, 'weight', e.target.value)}
                placeholder="lb"
                className="border border-gray-300 rounded px-2 py-1 text-sm w-full focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
              <input
                type="number"
                min="1"
                value={set.reps || ''}
                onChange={(e) => updateSet(ei, si, 'reps', e.target.value)}
                placeholder="reps"
                className="border border-gray-300 rounded px-2 py-1 text-sm w-full focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
              <div className="flex gap-1">
                <input
                  type="number"
                  min="1"
                  max="10"
                  step="0.5"
                  value={set.rpe || ''}
                  onChange={(e) => updateSet(ei, si, 'rpe', e.target.value)}
                  placeholder="—"
                  className="border border-gray-300 rounded px-2 py-1 text-sm w-full focus:outline-none focus:ring-1 focus:ring-indigo-500"
                />
                {/* Only show the remove button when there is more than one set */}
                {entry.sets.length > 1 && (
                  <button
                    onClick={() => removeSet(ei, si)}
                    className="text-gray-400 hover:text-red-500 px-1 text-lg leading-none"
                    title="Remove set"
                  >
                    ×
                  </button>
                )}
              </div>
            </div>
          ))}

          <button
            onClick={() => addSet(ei)}
            className="text-sm text-indigo-600 hover:text-indigo-800 font-medium"
          >
            + Add set
          </button>
        </div>
      ))}

      {/* Only show notes + save once at least one exercise is added */}
      {entries.length > 0 && (
        <>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Session notes (optional)"
            rows={2}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />

          {error && <p className="text-sm text-red-600">{error}</p>}

          <button
            onClick={saveSession}
            disabled={saving}
            className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold py-3 rounded-xl transition-colors"
          >
            {saving ? 'Saving…' : 'Save Session'}
          </button>
        </>
      )}
    </div>
  );
}
