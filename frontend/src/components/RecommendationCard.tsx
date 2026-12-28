import { useState } from 'react';
import type { EvidencePoint, Recommendation } from '../types';

interface Props {
  recommendation: Recommendation;
  onAccept: () => void;
  onOverride: (reason: string) => void;
  onRegenerate?: () => Promise<void>;
}

// Colour-codes the confidence score: green ≥ 0.8, yellow ≥ 0.5, red below.
function ConfidenceBadge({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const colour =
    value >= 0.8
      ? 'bg-green-100 text-green-800'
      : value >= 0.5
      ? 'bg-yellow-100 text-yellow-800'
      : 'bg-red-100 text-red-800';
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${colour}`}>
      {pct}% confidence
    </span>
  );
}

// Renders one row of the evidence table.
function EvidenceRow({ point }: { point: EvidencePoint }) {
  const date = new Date(point.date).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
  });
  return (
    <tr className="text-sm text-gray-700">
      <td className="py-1 pr-4 text-gray-500">{date}</td>
      <td className="py-1 pr-4">{point.weight} lb</td>
      <td className="py-1 pr-4">{point.reps} reps</td>
      <td className="py-1">{point.rpe != null ? point.rpe : '—'}</td>
    </tr>
  );
}

export default function RecommendationCard({ recommendation, onAccept, onOverride, onRegenerate }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [overriding, setOverriding] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [overrideReason, setOverrideReason] = useState('');
  const [overrideError, setOverrideError] = useState('');

  function handleOverrideSubmit() {
    if (!overrideReason.trim()) {
      setOverrideError('Please provide a reason for overriding this recommendation.');
      return;
    }
    onOverride(overrideReason.trim());
    setOverriding(false);
    setOverrideReason('');
    setOverrideError('');
  }

  // Rule name formatted for display: "linear" → "Linear Progression"
  const ruleLabel: Record<string, string> = {
    linear: 'Linear Progression',
    double_progression: 'Double Progression',
    rpe_based: 'RPE-Based',
    step_loading: 'Step Loading',
  };

  return (
    <div className="border border-gray-200 rounded-2xl bg-white shadow-sm overflow-hidden">
      {/* Header row: rule badge + confidence */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-gray-100 bg-gray-50">
        <span className="text-xs font-medium text-gray-500 uppercase tracking-wide">
          {ruleLabel[recommendation.rule_name] ?? recommendation.rule_name}
        </span>
        <ConfidenceBadge value={recommendation.confidence} />
      </div>

      <div className="px-5 py-4 space-y-3">
        {/* Main recommendation text — e.g. "Increase weight to 82.5 kg" */}
        <p className="text-lg font-semibold text-gray-900">
          {recommendation.recommendation_text}
        </p>

        {/* Claude-generated coaching explanation */}
        <p className="text-sm text-gray-600 leading-relaxed">
          {recommendation.natural_language_explanation}
        </p>

        {onRegenerate && (
          <button
            onClick={async () => {
              setRegenerating(true);
              await onRegenerate();
              setRegenerating(false);
            }}
            disabled={regenerating}
            className="text-xs text-indigo-500 hover:text-indigo-700 disabled:text-gray-400 font-medium"
          >
            {regenerating ? 'Regenerating…' : '↺ Regenerate explanation'}
          </button>
        )}

        {/* Trigger condition pill */}
        <p className="text-xs text-gray-400 italic">{recommendation.trigger_condition}</p>

        {/* Expand/collapse evidence panel */}
        <button
          onClick={() => setExpanded((v) => !v)}
          className="text-xs text-indigo-600 hover:text-indigo-800 font-medium"
        >
          {expanded ? '▲ Hide evidence' : '▼ Show evidence'}
        </button>

        {expanded && (
          <div className="pt-2 space-y-3">
            {/* Evidence table */}
            {recommendation.evidence_data_points.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-1">
                  Evidence
                </p>
                <table className="w-full text-left">
                  <thead>
                    <tr className="text-xs text-gray-400 uppercase">
                      <th className="pr-4 pb-1 font-medium">Date</th>
                      <th className="pr-4 pb-1 font-medium">Weight</th>
                      <th className="pr-4 pb-1 font-medium">Reps</th>
                      <th className="pb-1 font-medium">RPE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recommendation.evidence_data_points.map((pt, i) => (
                      <EvidenceRow key={i} point={pt} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}


          </div>
        )}

        {/* Action buttons — Accept or Override */}
        {!overriding ? (
          <div className="flex gap-3 pt-1">
            <button
              onClick={onAccept}
              className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold py-2 rounded-lg transition-colors"
            >
              Accept
            </button>
            <button
              onClick={() => setOverriding(true)}
              className="flex-1 border border-gray-300 hover:border-gray-400 text-gray-700 text-sm font-semibold py-2 rounded-lg transition-colors"
            >
              Override
            </button>
          </div>
        ) : (
          <div className="space-y-2 pt-1">
            <p className="text-sm font-medium text-gray-700">
              Why are you overriding this recommendation?
            </p>
            <textarea
              value={overrideReason}
              onChange={(e) => {
                setOverrideReason(e.target.value);
                setOverrideError('');
              }}
              rows={2}
              placeholder="e.g. Felt fatigued, deload week, travelling…"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            {overrideError && (
              <p className="text-xs text-red-600">{overrideError}</p>
            )}
            <div className="flex gap-3">
              <button
                onClick={handleOverrideSubmit}
                className="flex-1 bg-orange-500 hover:bg-orange-600 text-white text-sm font-semibold py-2 rounded-lg transition-colors"
              >
                Confirm Override
              </button>
              <button
                onClick={() => {
                  setOverriding(false);
                  setOverrideReason('');
                  setOverrideError('');
                }}
                className="flex-1 border border-gray-300 text-gray-600 text-sm py-2 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
