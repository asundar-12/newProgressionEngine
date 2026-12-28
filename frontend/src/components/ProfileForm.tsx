import { useEffect, useState } from 'react';
import { getProfile, updateProfile, type UserProfileData } from '../api/client';

export default function ProfileForm() {
  const [profile, setProfile] = useState<UserProfileData | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getProfile().then(setProfile).catch(() => setError('Failed to load profile.'));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!profile) return;
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const updated = await updateProfile(profile);
      setProfile(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch {
      setError('Failed to save profile. Please try again.');
    } finally {
      setSaving(false);
    }
  }

  function set<K extends keyof UserProfileData>(key: K, value: UserProfileData[K]) {
    setProfile((p) => p ? { ...p, [key]: value } : p);
  }

  if (!profile) {
    return (
      <div className="text-center py-12 text-gray-400 text-sm">
        {error ?? 'Loading…'}
      </div>
    );
  }

  const weightLabel = profile.unit_system === 'metric' ? 'kg' : 'lb';
  const bodyWeightDisplay = profile.body_weight_kg != null
    ? profile.unit_system === 'imperial'
      ? Math.round(profile.body_weight_kg * 2.20462 * 10) / 10
      : profile.body_weight_kg
    : '';

  function handleBodyWeightChange(raw: string) {
    if (raw === '') { set('body_weight_kg', null); return; }
    const num = parseFloat(raw);
    if (isNaN(num)) return;
    const kg = profile!.unit_system === 'imperial' ? num / 2.20462 : num;
    set('body_weight_kg', Math.round(kg * 100) / 100);
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold text-gray-900">Your Profile</h2>
      <p className="text-sm text-gray-500">
        These details improve your progression recommendations.
      </p>

      <form onSubmit={handleSave} className="space-y-5">

        {/* Goal */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">Primary Goal</label>
          <div className="flex gap-3">
            {(['strength', 'hypertrophy', 'endurance'] as const).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => set('primary_goal', g)}
                className={`flex-1 py-2 rounded-lg text-sm font-medium border transition-colors ${
                  profile.primary_goal === g
                    ? 'bg-indigo-600 text-white border-indigo-600'
                    : 'border-gray-300 text-gray-600 hover:border-indigo-400'
                }`}
              >
                {g.charAt(0).toUpperCase() + g.slice(1)}
              </button>
            ))}
          </div>
          <p className="text-xs text-gray-400 mt-1">
            {profile.primary_goal === 'strength' && 'Recs optimised for 3–5 rep ranges.'}
            {profile.primary_goal === 'hypertrophy' && 'Recs optimised for 8–12 rep ranges.'}
            {profile.primary_goal === 'endurance' && 'Recs optimised for 15–20 rep ranges.'}
          </p>
        </div>

        {/* Experience + Frequency */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Experience Level</label>
            <select
              value={profile.experience_level}
              onChange={(e) => set('experience_level', e.target.value)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="beginner">Beginner</option>
              <option value="intermediate">Intermediate</option>
              <option value="advanced">Advanced</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Sessions / Week</label>
            <select
              value={profile.training_frequency_per_week ?? ''}
              onChange={(e) => set('training_frequency_per_week', e.target.value ? Number(e.target.value) : null)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">Not set</option>
              {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                <option key={n} value={n}>{n}×</option>
              ))}
            </select>
          </div>
        </div>

        {/* Age + Sex */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Age</label>
            <input
              type="number"
              min={13}
              max={100}
              value={profile.age ?? ''}
              onChange={(e) => set('age', e.target.value ? Number(e.target.value) : null)}
              placeholder="e.g. 28"
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Sex</label>
            <select
              value={profile.sex ?? ''}
              onChange={(e) => set('sex', e.target.value || null)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">Not set</option>
              <option value="male">Male</option>
              <option value="female">Female</option>
              <option value="other">Other</option>
            </select>
          </div>
        </div>

        {/* Body weight + Unit system */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Body Weight ({weightLabel})
            </label>
            <input
              type="number"
              min={0}
              step={0.1}
              value={bodyWeightDisplay}
              onChange={(e) => handleBodyWeightChange(e.target.value)}
              placeholder={`e.g. ${profile.unit_system === 'metric' ? '80' : '176'}`}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Units</label>
            <select
              value={profile.unit_system}
              onChange={(e) => set('unit_system', e.target.value)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="imperial">Imperial (lb)</option>
              <option value="metric">Metric (kg)</option>
            </select>
          </div>
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={saving}
          className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold py-3 rounded-xl transition-colors"
        >
          {saving ? 'Saving…' : saved ? 'Saved!' : 'Save Profile'}
        </button>
      </form>
    </div>
  );
}
