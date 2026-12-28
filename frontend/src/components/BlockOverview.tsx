import type { SessionListResponse } from '../types';

interface Props {
  sessions: SessionListResponse[];
  blockName?: string;
}

// Returns the ISO week number (1–53) for a given date.
// Used to group sessions by week for the volume bar.
function isoWeek(date: Date) {
  const d = new Date(date.valueOf());
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() + 4 - (d.getDay() || 7));
  const yearStart = new Date(d.getFullYear(), 0, 1);
  return Math.ceil(((d.valueOf() - yearStart.valueOf()) / 86400000 + 1) / 7);
}

export default function BlockOverview({ sessions, blockName }: Props) {
  if (sessions.length === 0) {
    return (
      <div className="border border-gray-200 rounded-2xl p-6 text-center text-gray-400 text-sm bg-white">
        No sessions in this block yet.
      </div>
    );
  }

  // Group session counts by ISO week so we can render a weekly frequency bar
  const weekCounts: Record<number, number> = {};
  for (const s of sessions) {
    const w = isoWeek(new Date(s.date));
    weekCounts[w] = (weekCounts[w] ?? 0) + 1;
  }
  const weeks = Object.keys(weekCounts)
    .map(Number)
    .sort((a, b) => a - b);
  const maxCount = Math.max(...Object.values(weekCounts));

  // Block-level totals
  const totalSessions = sessions.length;
  const totalExercises = sessions.reduce((acc, s) => acc + s.exercise_count, 0);
  const avgExercisesPerSession =
    totalSessions > 0 ? (totalExercises / totalSessions).toFixed(1) : '—';

  const firstDate = new Date(sessions[sessions.length - 1].date).toLocaleDateString(
    undefined, { month: 'short', day: 'numeric' },
  );
  const lastDate = new Date(sessions[0].date).toLocaleDateString(
    undefined, { month: 'short', day: 'numeric' },
  );

  return (
    <div className="border border-gray-200 rounded-2xl bg-white shadow-sm overflow-hidden">
      {/* Header */}
      <div className="px-5 py-3 border-b border-gray-100 bg-gray-50 flex items-center justify-between">
        <span className="font-semibold text-gray-800">
          {blockName ?? 'Training Block'}
        </span>
        <span className="text-xs text-gray-400">
          {firstDate} – {lastDate}
        </span>
      </div>

      <div className="px-5 py-4 space-y-5">
        {/* Block stats */}
        <div className="grid grid-cols-3 gap-4">
          <BlockStat label="Sessions" value={totalSessions} />
          <BlockStat label="Total exercises" value={totalExercises} />
          <BlockStat label="Avg / session" value={avgExercisesPerSession} />
        </div>

        {/* Weekly frequency bars */}
        {weeks.length > 0 && (
          <div>
            <p className="text-xs font-semibold text-gray-400 uppercase mb-2">
              Weekly Session Frequency
            </p>
            <div className="flex items-end gap-1.5">
              {weeks.map((w) => {
                const count = weekCounts[w];
                // Bar height scales to the week with the most sessions
                const heightPct = Math.round((count / maxCount) * 100);
                return (
                  <div key={w} className="flex flex-col items-center gap-1 flex-1">
                    <span className="text-xs text-gray-500">{count}</span>
                    {/*
                      The bar height is set via inline style because Tailwind
                      can't generate dynamic class names from runtime values.
                      `style={{ height: … }}` is the standard React escape hatch.
                    */}
                    <div
                      className="w-full bg-indigo-400 rounded-t"
                      style={{ height: `${Math.max(heightPct, 8)}px` }}
                      title={`Week ${w}: ${count} session${count !== 1 ? 's' : ''}`}
                    />
                    <span className="text-xs text-gray-400">W{w}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function BlockStat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="text-center">
      <p className="text-xl font-bold text-gray-900">{value}</p>
      <p className="text-xs text-gray-400 uppercase tracking-wide">{label}</p>
    </div>
  );
}
