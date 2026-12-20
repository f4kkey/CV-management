import React from 'react';

export const blankRequirement = { category: 'skill', label: '', description: '', required: false };
export const categories = {
  skill: 'Skill', work_experience: 'Work experience', education: 'Education',
  language: 'Language', certification: 'Certification', location: 'Location',
  availability: 'Availability', custom: 'Other',
};

export default function RequirementFields({ draft, onChange }) {
  const field = (name, value) => onChange({ ...draft, [name]: value });
  return <div className="form-grid">
      <label>Category<select value={draft.category} onChange={event => field('category', event.target.value)}>{Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Requirement<input required maxLength={255} value={draft.label} onChange={event => field('label', event.target.value)} placeholder="Python, English, 3 years backend…" /></label>
      <label className="wide-field">Description<textarea maxLength={5000} value={draft.description} onChange={event => field('description', event.target.value)} /></label>
      <label className="check-field"><input type="checkbox" checked={draft.required} onChange={event => field('required', event.target.checked)} /> Required</label>
    </div>;
}
