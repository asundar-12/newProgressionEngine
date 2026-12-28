import type { SessionResponse } from '../types';

interface Props {
  session: SessionResponse;
}

// Epley formula — same as backend: weight × (1 + reps / 30)
function epley(weight: number, reps: number) {
  return weight * (1 + reps / 30);
}

export default function SessionSummary({ session }: Props) {
  // Aggregate totals across all exercise entries and sets in this session
  let totalSets = 0;
  let totalReps = 0;
  let totalVolume = 0;
  let bestEstimated1rm = 0;

  // Collect RPE values so we can build a heatmap (one cell per set)
  const rpeValues: (number | null)[] = [];

  for (const entry of session.exercise_entries) {
    for (const set of entry.sets) {
      totalSets++;
      totalReps += set.reps;
      totalVolume += set.weight * set.reps;
      bestEstimated1rm = Math.max(bestEstimated1rm, epley(set.weight, set.reps));
      rpeValues.push(set.rpe);
    }
  }

  const date = new Date(session.date).toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });

  return (
    <div className="border border-gray-200 rounded-2xl bg-white shadow-sm overflow-hidden">
      {/* Header */}
      <div className="px-5 py-3 border-b border-gray-100 bg-gray-50 flex items-center justify-between">
        <span className="font-semibold text-gray-800">{date}</span>
        <span className="text-xs text-gray-400">
          {session.exercise_entries.length} exercise
          {session.exercise_entries.length !== 1 ? 's' : ''}
        </span>
      </div>

      <div className="px-5 py-4 space-y-4">
        {/* Summary stats */}
        <div className="grid grid-cols-4 gap-3">
          <Stat label="Sets" value={totalSets} />
          <Stat label="Reps" value={totalReps} />
          <Stat label="Volume" value={`${Math.round(totalVolume).toLocaleString()} lb`} />
          <Stat label="Best 1RM" value={`${bestEstimated1rm.toFixed(1)} lb`} />
        </div>

        {/* RPE heatmap — one coloured cell per set */}
        {rpeValues.some((v) => v != null) && (
          <div>
            <p className="text-xs font-semibold text-gray-400 uppercase mb-2">RPE Heatmap</p>
            <div className="flex flex-wrap gap-1">
              {rpeValues.map((rpe, i) => (
                <RpeCell key={i} rpe={rpe} />
              ))}
            </div>
            <div className="flex gap-3 mt-2 text-xs text-gray-400">
              <span>
                <span className="inline-block w-3 h-3 rounded-sm bg-green-200 mr-1 align-middle" />
                Easy (≤6)
              </span>
              <span>
                <span className="inline-block w-3 h-3 rounded-sm bg-yellow-200 mr-1 align-middle" />
                Moderate (7–8)
              </span>
              <span>
                <span className="inline-block w-3 h-3 rounded-sm bg-red-300 mr-1 align-middle" />
                Hard (≥9)
              </span>
            </div>
          </div>
        )}

        {/* Notes */}
        {session.notes && (
          <p className="text-sm text-gray-500 italic">"{session.notes}"</p>
        )}
      </div>
    </div>
  );
}

// Small stat tile used in the summary grid
function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="text-center">
      <p className="text-lg font-bold text-gray-900">{value}</p>
      <p className="text-xs text-gray-400 uppercase tracking-wide">{label}</p>
    </div>
  );
}

// One RPE cell in the heatmap. Colour encodes intensity level.
function RpeCell({ rpe }: { rpe: number | null }) {
  if (rpe == null) {
    return (
      <div
        className="w-7 h-7 rounded-sm bg-gray-100 flex items-center justify-center text-xs text-gray-400"
        title="No RPE recorded"
      >
        —
      </div>
    );
  }
  const colour =
    rpe >= 9 ? 'bg-red-300 text-red-900' :
    rpe >= 7 ? 'bg-yellow-200 text-yellow-900' :
               'bg-green-200 text-green-900';
  return (
    <div
      className={`w-7 h-7 rounded-sm flex items-center justify-center text-xs font-semibold ${colour}`}
      title={`RPE ${rpe}`}
    >
      {rpe}
    </div>
  );
}
