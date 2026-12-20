import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import CandidateShell from '../../app/layout/CandidateShell';
import { api, jsonOptions } from '../../shared/api/api';
import JobForm from './JobForm';
import RequirementFields, { blankRequirement } from './RequirementFields';

export default function JobCreatePage() {
  const navigate = useNavigate();
  const [requirements, setRequirements] = useState([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const sequence = useRef(0);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);

  async function save(fields) {
    if (request.current) return;
    const entries = requirements.map(({ draft }, position) => ({ ...draft, label: draft.label.trim(), position }));
    const seen = new Set(entries.map(entry => entry.category + ':' + entry.label.replace(/\s+/g, ' ').toLowerCase()));
    if (entries.some(entry => !entry.label) || seen.size !== entries.length) {
      setError('Enter distinct requirement labels within each category.');
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setSaving(true);
    setError('');
    try {
      const job = await api('/jobs', {
        ...jsonOptions('POST', { ...fields, requirements: entries }),
        signal: controller.signal,
      });
      if (!controller.signal.aborted) navigate('/jobs/' + job.id, { replace: true });
    } catch (problem) {
      if (!controller.signal.aborted) setError(problem.message);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }

  return <CandidateShell>
    <Link className="back-link" to="/jobs">‹ Jobs</Link>
    <header className="page-header"><h1>Create job</h1></header>
    {error && <p role="alert" className="error">{error}</p>}
    <JobForm saving={saving} onSave={save} onCancel={() => navigate('/jobs')}>
      <fieldset disabled={saving} className="new-job-requirements">
        <header><h2>Requirements</h2>
          <button type="button" className="secondary" disabled={requirements.length >= 100} onClick={() => {
            const key = sequence.current++;
            setRequirements(items => [...items, { key, draft: { ...blankRequirement } }]);
          }}>Add requirement</button>
        </header>
        {requirements.map(({ key, draft }, index) => <fieldset key={key} className="new-job-requirement">
          <legend>Requirement {index + 1}</legend>
          <RequirementFields draft={draft} onChange={next => setRequirements(items => items.map(item =>
            item.key === key ? { key, draft: next } : item))} />
          <button type="button" className="danger-text" onClick={() => {
            setRequirements(items => items.filter(item => item.key !== key));
          }}>Remove requirement</button>
        </fieldset>)}
      </fieldset>
    </JobForm>
  </CandidateShell>;
}
