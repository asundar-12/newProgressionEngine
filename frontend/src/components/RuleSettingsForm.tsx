import { useEffect, useState } from 'react';
import axios from 'axios';
import { getRuleSettings, saveRuleConfig } from '../api/client';
import type { RuleConfiguration, RuleName, RuleSettings } from '../types';

interface Props {
  exerciseId: string;
  onSaved: () => void;
}

interface Field {
  key: string;
  label: string;
  min: number;
  max?: number;
  step: number;
  advanced?: boolean;
}

const INCREMENT: Field = { key: 'weight_increment', label: 'Weight increase (lb)', min: 0.25, step: 0.25 };
const REPS: Field = { key: 'required_reps', label: 'Required reps', min: 1, step: 1 };
const TOP_SET_FIELDS: Field[] = [
  { key: 'required_sets', label: 'Top sets', min: 1, step: 1 },
  REPS,
  { key: 'backoff_sets', label: 'Back-off sets', min: 0, step: 1 },
  { key: 'backoff_reps', label: 'Back-off reps', min: 1, step: 1 },
];

const RULES: Record<RuleName, { label: string; description: string; fields: Field[] }> = {
  linear: {
    label: 'Linear Progression',
    description: 'Add weight every time you complete all your sets and reps.',
    fields: [INCREMENT, { key: 'required_sets', label: 'Required sets', min: 1, step: 1 }, REPS],
  },
  double_progression: {
    label: 'Double Progression',
    description: 'Build up reps within a range, then add weight and start the range again.',
    fields: [
      { key: 'min_reps', label: 'Minimum reps', min: 1, step: 1 },
      { key: 'max_reps', label: 'Maximum reps', min: 2, step: 1 },
      INCREMENT,
    ],
  },
  rpe_based: {
    label: 'RPE-Based',
    description: 'Adjust weight by how hard your top sets feel. Log RPE on every set to use this.',
    fields: [
      { key: 'target_rpe', label: 'Target RPE', min: 1, max: 10, step: 0.5 },
      { ...INCREMENT, label: 'Increase per RPE point (lb)' },
      ...TOP_SET_FIELDS,
      { key: 'equipment_increment', label: 'Smallest weight jump (lb)', min: 0.25, step: 0.25 },
      { key: 'session_window', label: 'Sessions to average', min: 1, step: 1, advanced: true },
      { key: 'drift_threshold', label: 'RPE points off target to act', min: 0.1, step: 0.1, advanced: true },
      { key: 'reduce_threshold', label: 'RPE points over target to reduce', min: 0.1, step: 0.1, advanced: true },
      { key: 'min_sessions_to_reduce', label: 'Sessions before reducing', min: 1, step: 1, advanced: true },
      { key: 'max_increase_multiplier', label: 'Max increase (× increment)', min: 0.5, step: 0.5, advanced: true },
      { key: 'max_increase_percent', label: 'Max increase (% of weight)', min: 0.5, max: 100, step: 0.5, advanced: true },
      { key: 'reduction_percent', label: 'Reduction (% of weight)', min: 0.5, max: 99.5, step: 0.5, advanced: true },
    ],
  },
  step_loading: {
    label: 'Step Loading',
    description: 'Hold the same weight for several successful sessions, then add weight.',
    fields: [{ key: 'hold_sessions', label: 'Sessions to hold', min: 1, step: 1 }, INCREMENT, ...TOP_SET_FIELDS],
  },
};

const RULE_NAMES = Object.keys(RULES) as RuleName[];

/** Settings the user has saved, as input text. Blank inputs mean "use the default". */
function toInputs(config: RuleConfiguration): Record<string, string> {
  return Object.fromEntries(
    Object.entries(config)
      .filter(([key]) => key !== 'rule_name')
      .map(([key, value]) => [key, String(value)]),
  );
}

/** Pull the validation message out of a FastAPI 422 response, if there is one. */
function errorMessage(err: unknown): string {
  const detail = axios.isAxiosError(err) ? err.response?.data?.detail : undefined;
  const message: string | undefined = Array.isArray(detail) ? detail[0]?.msg : undefined;
  return message
    ? `Could not save: ${message.replace(/^Value error, /, '')}`
    : 'Could not save the rule. Please try again.';
}

export default function RuleSettingsForm({ exerciseId, onSaved }: Props) {
  const [settings, setSettings] = useState<RuleSettings | null>(null);
  const [ruleName, setRuleName] = useState<RuleName>('linear');
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function showSaved(saved: RuleSettings) {
    setSettings(saved);
    setRuleName(saved.config.rule_name);
    setInputs(toInputs(saved.config));
  }

  // The parent sets key={exerciseId}, so this runs once per exercise with fresh state
  useEffect(() => {
    getRuleSettings(exerciseId)
      .then(showSaved)
      .catch(() => setError('Could not load the progression rule.'));
  }, [exerciseId]);

  if (!settings) {
    return <p className={`text-sm ${error ? 'text-red-600' : 'text-gray-400'}`}>{error ?? 'Loading rule…'}</p>;
  }

  const rule = RULES[ruleName];
  const defaults = settings.defaults[ruleName];
  const savedRule = RULES[settings.config.rule_name];

  function changeRule(name: RuleName) {
    setRuleName(name);
    setInputs(name === settings!.config.rule_name ? toInputs(settings!.config) : {});
    setError(null);
  }

  function cancel() {
    showSaved(settings!);
    setError(null);
    setEditing(false);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const values = Object.entries(inputs)
        .filter(([, value]) => value !== '')
        .map(([key, value]) => [key, Number(value)]);
      const config = { rule_name: ruleName, ...Object.fromEntries(values) } as RuleConfiguration;
      showSaved(await saveRuleConfig(exerciseId, config));
      setEditing(false);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  function placeholder(key: string): string {
    // A null default means "same as required reps"
    return String(defaults[key] ?? (inputs.required_reps || defaults.required_reps));
  }

  function renderField(field: Field) {
    return (
      <label key={field.key} className="flex flex-col justify-between text-xs font-medium text-gray-600">
        {field.label}
        <input
          type="number"
          min={field.min}
          max={field.max}
          step={field.step}
          value={inputs[field.key] ?? ''}
          placeholder={placeholder(field.key)}
          onChange={(e) => setInputs((prev) => ({ ...prev, [field.key]: e.target.value }))}
          className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm font-normal focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
      </label>
    );
  }

  const adjustments = Object.entries(settings.profile_adjustments);
  const fieldLabel = (key: string) => savedRule.fields.find((f) => f.key === key)?.label ?? key;

  return (
    <div className="border border-gray-200 rounded-xl bg-white px-4 py-3 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-gray-800">{savedRule.label}</p>
          <p className="text-xs text-gray-500">{savedRule.description}</p>
          {adjustments.length > 0 && (
            <p className="text-xs text-amber-700 mt-1">
              Adjusted by your profile: {adjustments.map(([key, value]) => `${fieldLabel(key)} ${value}`).join(', ')}
            </p>
          )}
        </div>
        {!editing && (
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="text-sm text-indigo-600 hover:text-indigo-800 font-medium shrink-0"
          >
            Change rule
          </button>
        )}
      </div>

      {editing && (
        <form onSubmit={save} className="space-y-4 border-t border-gray-100 pt-3">
          <label className="block text-xs font-medium text-gray-600">
            Progression rule
            <select
              value={ruleName}
              onChange={(e) => changeRule(e.target.value as RuleName)}
              className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm font-normal bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {RULE_NAMES.map((name) => (
                <option key={name} value={name}>{RULES[name].label}</option>
              ))}
            </select>
          </label>
          <p className="text-xs text-gray-500">{rule.description} Leave a setting blank to use its default.</p>

          <div className="grid grid-cols-2 gap-3">
            {rule.fields.filter((f) => !f.advanced).map(renderField)}
          </div>

          {rule.fields.some((f) => f.advanced) && (
            <details>
              <summary className="text-xs text-indigo-600 font-medium cursor-pointer">Advanced settings</summary>
              <div className="grid grid-cols-2 gap-3 mt-3">
                {rule.fields.filter((f) => f.advanced).map(renderField)}
              </div>
            </details>
          )}

          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex gap-3">
            <button
              type="submit"
              disabled={saving}
              className="flex-1 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold py-2 rounded-lg transition-colors"
            >
              {saving ? 'Saving…' : 'Save rule'}
            </button>
            <button
              type="button"
              onClick={cancel}
              className="flex-1 border border-gray-300 text-gray-600 text-sm py-2 rounded-lg hover:bg-gray-50 transition-colors"
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
