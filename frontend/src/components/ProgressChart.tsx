import { useEffect, useState } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { getExerciseHistory } from '../api/client';
import type { ExerciseHistoryPoint } from '../types';

interface Props {
  exerciseId: string;
  exerciseName?: string;
}

// The three metrics the user can switch between
type Metric = 'weight' | 'volume' | 'estimated_1rm';

const METRIC_LABELS: Record<Metric, string> = {
  weight: 'Max Weight (lb)',
  volume: 'Volume (lb)',
  estimated_1rm: 'Est. 1RM (lb)',
};

// Formats an ISO date string into "Mar 15" for the X-axis tick labels
function shortDate(iso: string) {
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export default function ProgressChart({ exerciseId, exerciseName }: Props) {
  const [data, setData] = useState<ExerciseHistoryPoint[]>([]);
  const [metric, setMetric] = useState<Metric>('estimated_1rm');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  // Fetch history whenever the exercise changes
  useEffect(() => {
    setLoading(true);
    setError(false);
    getExerciseHistory(exerciseId)
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [exerciseId]);

  // Transform raw history points into the shape Recharts expects:
  // [{ label: "Mar 15", value: 120.5 }, ...]
  // We keep only the selected metric as "value" so the tooltip label is consistent.
  const chartData = data.map((pt) => ({
    label: shortDate(pt.date),
    value: pt[metric],
  }));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-gray-900">
          {exerciseName ?? 'Exercise'} — Progress
        </h3>

        {/* Metric selector tabs */}
        <div className="flex gap-1 bg-gray-100 rounded-lg p-1">
          {(Object.keys(METRIC_LABELS) as Metric[]).map((m) => (
            <button
              key={m}
              onClick={() => setMetric(m)}
              className={`text-xs px-3 py-1 rounded-md transition-colors font-medium ${
                metric === m
                  ? 'bg-white text-indigo-700 shadow-sm'
                  : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              {m === 'estimated_1rm' ? 'Est. 1RM' : m === 'weight' ? 'Weight' : 'Volume'}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="h-48 flex items-center justify-center text-gray-400 text-sm">
          Loading…
        </div>
      )}

      {error && (
        <div className="h-48 flex items-center justify-center text-red-500 text-sm">
          Failed to load chart data.
        </div>
      )}

      {!loading && !error && data.length === 0 && (
        <div className="h-48 flex items-center justify-center text-gray-400 text-sm">
          No history yet. Log some sessions to see your progress here.
        </div>
      )}

      {!loading && !error && data.length > 0 && (
        <>
          {/*
            ResponsiveContainer stretches the chart to fill its parent's width.
            height="100%" requires a fixed pixel height on the parent — 260px here.
          */}
          <div style={{ height: 260 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />

                {/* X-axis: session dates */}
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: '#9ca3af' }}
                  axisLine={false}
                  tickLine={false}
                />

                {/* Y-axis: auto-scaled to the data range, labelled with the metric */}
                <YAxis
                  tick={{ fontSize: 11, fill: '#9ca3af' }}
                  axisLine={false}
                  tickLine={false}
                  width={45}
                  label={{
                    value: METRIC_LABELS[metric],
                    angle: -90,
                    position: 'insideLeft',
                    offset: 10,
                    style: { fontSize: 10, fill: '#9ca3af' },
                  }}
                />

                {/*
                  Tooltip renders on hover. `formatter` rounds the value to 1 decimal
                  place and appends " kg" for readability.
                */}
                <Tooltip
                  formatter={(v) => [`${Number(v).toFixed(1)} lb`, METRIC_LABELS[metric]]}
                  labelStyle={{ fontSize: 12, color: '#374151' }}
                  contentStyle={{
                    borderRadius: 8,
                    border: '1px solid #e5e7eb',
                    fontSize: 12,
                  }}
                />

                <Legend wrapperStyle={{ fontSize: 12 }} />

                {/* The actual line: dot on each data point, smooth curve */}
                <Line
                  type="monotone"
                  dataKey="value"
                  name={METRIC_LABELS[metric]}
                  stroke="#6366f1"
                  strokeWidth={2}
                  dot={{ r: 3, fill: '#6366f1' }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <p className="text-xs text-gray-400 text-right">
            {data.length} session{data.length !== 1 ? 's' : ''} recorded
          </p>
        </>
      )}
    </div>
  );
}
