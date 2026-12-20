import React, { useEffect, useState } from 'react';

const employmentTypes = [
  ['full_time', 'Full-time'],
  ['part_time', 'Part-time'],
  ['contract', 'Contract'],
  ['temporary', 'Temporary'],
  ['internship', 'Internship'],
  ['other', 'Other'],
];

const blankJob = {
  title: '', department: null, location: null, employment_type: null,
  description: '', minimum_experience: null, maximum_experience: null,
};

export function employmentLabel(value) {
  return employmentTypes.find(([key]) => key === value)?.[1] || value;
}

export default function JobForm({ job = blankJob, onSave, onCancel, saving, readOnly }) {
  const [draft, setDraft] = useState(job);
  useEffect(() => setDraft(job), [job]);
  const legacyType = draft.employment_type
    && !employmentTypes.some(([key]) => key === draft.employment_type);

  function field(name, value) {
    setDraft(current => ({ ...current, [name]: value }));
  }

  function submit(event) {
    event.preventDefault();
    if (!draft.title.trim()) return;
    const {
      title, department, location, employment_type,
      description, minimum_experience, maximum_experience,
    } = draft;
    onSave({
      title: title.trim(),
      department: department?.trim() || null,
      location: location?.trim() || null,
      employment_type,
      description,
      minimum_experience,
      maximum_experience,
    });
  }

  return <form className="detail-card job-form" onSubmit={submit}>
    <div className="card-heading"><h2>{job.id ? 'Job information' : 'New job'}</h2></div>
    <fieldset className="form-grid job-fields" disabled={saving || readOnly}>
      <label>Job title<input required maxLength={255} value={draft.title} onChange={event => field('title', event.target.value)} /></label>
      <label>Department<input maxLength={255} value={draft.department || ''} onChange={event => field('department', event.target.value)} /></label>
      <label>Location<input maxLength={255} value={draft.location || ''} onChange={event => field('location', event.target.value)} /></label>
      <label>Employment type<select value={draft.employment_type || ''} onChange={event => field('employment_type', event.target.value || null)}>
        <option value="">Select employment type</option>
        {employmentTypes.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        {legacyType && <option value={draft.employment_type}>{draft.employment_type}</option>}
      </select></label>
      <label className="wide-field">Job description<textarea rows={5} maxLength={20000} value={draft.description} onChange={event => field('description', event.target.value)} /></label>
      <label>Minimum experience (years)<input type="number" min="0" step="any" value={draft.minimum_experience ?? ''} onChange={event => field('minimum_experience', event.target.value === '' ? null : event.target.valueAsNumber)} /></label>
      <label>Maximum experience (years)<input type="number" min={draft.minimum_experience ?? 0} step="any" value={draft.maximum_experience ?? ''} onChange={event => field('maximum_experience', event.target.value === '' ? null : event.target.valueAsNumber)} /></label>
    </fieldset>
    {!readOnly && <div className="editor-actions job-form-actions">
      {onCancel && <button type="button" className="secondary" disabled={saving} onClick={onCancel}>Cancel</button>}
      <button disabled={saving || !draft.title.trim()}>{job.id ? 'Save job' : 'Save draft'}</button>
    </div>}
  </form>;
}
