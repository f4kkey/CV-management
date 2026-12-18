import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import HiringManagerAssignments from '../accounts/HiringManagerAssignments';
import { useWorkspaceSession } from '../../app/auth/SessionWorkspace';
import JobProcessSummary from '../pipeline/JobProcessSummary';
import Icon from '../../shared/ui/Icon';

const blankRequirement = {
  category: 'skill', label: '', description: '', required: false, weight: 3,
  minimum_value: null, target_value: null, evidence_policy: 'profile', position: 0,
};
const categories = ['skill', 'work_experience', 'education', 'language', 'certification', 'location', 'availability', 'custom'];
const emptyToNull = value => value === '' ? null : value;

function JobForm({ job, onSave, disabled }) {
  const [draft, setDraft] = useState(job);
  useEffect(() => setDraft(job), [job]);
  const field = (name, value) => setDraft(current => ({ ...current, [name]: value }));
  return <form className="detail-card job-form" onSubmit={event => { event.preventDefault(); onSave({
    title: draft.title,
    department: emptyToNull(draft.department),
    description: draft.description,
    location: emptyToNull(draft.location),
    employment_type: emptyToNull(draft.employment_type),
    minimum_experience: emptyToNull(draft.minimum_experience),
    maximum_experience: emptyToNull(draft.maximum_experience),
  }); }}>
    <div className="card-heading"><h2>Job information</h2><button disabled={disabled}>Save job</button></div>
    <div className="form-grid">
      <label>Title<input required value={draft.title} onChange={event => field('title', event.target.value)} /></label>
      <label>Department<input value={draft.department || ''} onChange={event => field('department', event.target.value)} /></label>
      <label>Location<input value={draft.location || ''} onChange={event => field('location', event.target.value)} /></label>
      <label>Employment type<input value={draft.employment_type || ''} onChange={event => field('employment_type', event.target.value)} placeholder="Full-time, contract…" /></label>
      <label>Minimum experience<input type="number" min="0" step="0.5" value={draft.minimum_experience ?? ''} onChange={event => field('minimum_experience', event.target.value === '' ? '' : Number(event.target.value))} /></label>
      <label>Maximum experience<input type="number" min="0" step="0.5" value={draft.maximum_experience ?? ''} onChange={event => field('maximum_experience', event.target.value === '' ? '' : Number(event.target.value))} /></label>
      <label className="wide-field">Description<textarea value={draft.description} onChange={event => field('description', event.target.value)} /></label>
    </div>
  </form>;
}

function RequirementForm({ initial, onSave, onCancel, disabled }) {
  const [draft, setDraft] = useState(initial);
  useEffect(() => setDraft(initial), [initial]);
  const field = (name, value) => setDraft(current => ({ ...current, [name]: value }));
  return <form className="requirement-form" onSubmit={event => { event.preventDefault(); onSave({
    category: draft.category,
    label: draft.label,
    description: draft.description,
    required: draft.required,
    weight: draft.weight,
    minimum_value: emptyToNull(draft.minimum_value),
    target_value: emptyToNull(draft.target_value),
    evidence_policy: draft.evidence_policy,
    position: draft.position,
  }); }}>
    <div className="form-grid">
      <label>Category<select value={draft.category} onChange={event => field('category', event.target.value)}>{categories.map(item => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}</select></label>
      <label>Label<input required value={draft.label} onChange={event => field('label', event.target.value)} placeholder="Python, English, 3 years backend…" /></label>
      <label>Weight (1–5)<input type="number" min="1" max="5" value={draft.weight} onChange={event => field('weight', Number(event.target.value))} /></label>
      <label>Target value<input value={draft.target_value || ''} onChange={event => field('target_value', event.target.value)} placeholder="Advanced, professional…" /></label>
      <label>Minimum value<input type="number" min="0" step="0.5" value={draft.minimum_value ?? ''} onChange={event => field('minimum_value', event.target.value === '' ? '' : Number(event.target.value))} /></label>
      <label>Evidence source<select value={draft.evidence_policy} onChange={event => field('evidence_policy', event.target.value)}><option value="profile">Candidate profile</option><option value="cv">CV evidence</option><option value="recruiter">Recruiter review</option></select></label>
      <label className="wide-field">Description<textarea value={draft.description} onChange={event => field('description', event.target.value)} /></label>
      <label className="check-field"><input type="checkbox" checked={draft.required} onChange={event => field('required', event.target.checked)} /> Required requirement</label>
    </div>
    <div className="editor-actions"><button className="secondary" type="button" onClick={onCancel}>Cancel</button><button disabled={disabled}>Save requirement</button></div>
  </form>;
}

export default function JobDetailPage() {
  const { user } = useWorkspaceSession();
  const { jobId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const [job, setJob] = useState(null);
  const [editingRequirement, setEditingRequirement] = useState(null);
  const [addingRequirement, setAddingRequirement] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const requestedTab = searchParams.get('tab');
  const [tab, setTab] = useState(['overview', 'requirements', 'process'].includes(requestedTab) ? requestedTab : requestedTab === 'pipeline' ? 'process' : 'overview');
  const [confirmingRequirement, setConfirmingRequirement] = useState(null);
  const requirementDialog = useRef();

  async function load() {
    try { setJob(await api(`/jobs/${jobId}`)); setError(''); }
    catch (problem) { setError(problem.message); }
  }
  useEffect(() => { load(); }, [jobId]);
  useEffect(() => {
    const dialog = requirementDialog.current;
    if (!dialog) return;
    if (confirmingRequirement && !dialog.open) dialog.showModal();
    if (!confirmingRequirement && dialog.open) dialog.close();
  }, [confirmingRequirement]);

  function selectTab(value) {
    setTab(value);
    setSearchParams({ tab: value }, { replace: true });
  }

  async function action(path, options = { method: 'POST' }) {
    setSaving(true);
    try { setJob(await api(`/jobs/${jobId}${path}`, options)); setError(''); }
    catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  async function saveRequirement(payload) {
    setSaving(true);
    const path = editingRequirement ? `/requirements/${editingRequirement.id}` : '/requirements';
    const method = editingRequirement ? 'PATCH' : 'POST';
    try {
      await api(`/jobs/${jobId}${path}`, jsonOptions(method, payload));
      setAddingRequirement(false); setEditingRequirement(null); await load();
    } catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  async function removeRequirement(requirement) {
    setConfirmingRequirement(null);
    setSaving(true);
    try { await api(`/jobs/${jobId}/requirements/${requirement.id}`, { method: 'DELETE' }); await load(); }
    catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  async function moveRequirement(index, change) {
    const target = index + change;
    if (target < 0 || target >= job.requirements.length) return;
    const ids = job.requirements.map(item => item.id);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    await action('/requirements/order', jsonOptions('PUT', { requirement_ids: ids }));
  }

  if (!job) return <CandidateShell><Link className="back-link" to="/jobs"><Icon name="arrowLeft" size={15} /> Jobs</Link>{error ? <div className="error">{error}</div> : <div className="loading-line">Loading job…</div>}</CandidateShell>;
  const archived = job.status === 'archived';
  return <CandidateShell>
    <Link className="back-link" to="/jobs"><Icon name="arrowLeft" size={15} /> Jobs</Link>
    <div className="job-title"><div><span className={`job-status ${job.status}`}>{job.status}</span><h1>{job.title}</h1><p>{job.department || 'No department'} · {job.location || 'No location'}</p><div className="job-title-metrics"><span><strong>{job.active_application_count}</strong> active</span><span><strong>{job.application_count}</strong> total applications</span><span><strong>{job.hired_count}</strong> hired</span></div></div><div className="title-actions">
      {['open', 'paused'].includes(job.status) && <Link className="button secondary" to={`/pipeline?job=${job.id}`}>Open pipeline</Link>}
      {job.status === 'draft' && <button disabled={saving} onClick={() => action('/open')}>Open job</button>}
      {job.status === 'open' && <><button className="secondary" disabled={saving} onClick={() => action('/pause')}>Pause</button><button disabled={saving} onClick={() => action('/close')}>Close</button></>}
      {job.status === 'paused' && <><button disabled={saving} onClick={() => action('/open')}>Reopen</button><button className="secondary" disabled={saving} onClick={() => action('/close')}>Close</button></>}
      {job.status === 'closed' && <button disabled={saving} onClick={() => action('/open')}>Reopen</button>}
      {archived ? <button disabled={saving} onClick={() => action('/restore')}>Restore</button> : <button className="danger" disabled={saving} onClick={() => action('/archive')}>Archive</button>}
    </div></div>
    {error && <div className="error" role="alert">{error}</div>}
    {archived && <div className="archive-banner">This job is archived. Restore it before editing.</div>}
    <dialog ref={requirementDialog} className="confirm-dialog" onCancel={() => setConfirmingRequirement(null)} onClick={event => { if (event.target === event.currentTarget) setConfirmingRequirement(null); }}>
      {confirmingRequirement && <><div className="confirm-dialog-content"><h2>Remove {confirmingRequirement.label}?</h2><p>This requirement will no longer be used for this job. The action cannot be undone.</p></div><div className="confirm-dialog-actions"><button className="secondary" autoFocus onClick={() => setConfirmingRequirement(null)}>Cancel</button><button className="danger" onClick={() => removeRequirement(confirmingRequirement)}>Remove requirement</button></div></>}
    </dialog>
    <div className="job-tabs" role="tablist" aria-label="Job workspace">
      <button role="tab" aria-selected={tab === 'overview'} className={tab === 'overview' ? 'active' : ''} onClick={() => selectTab('overview')}>Overview</button>
      <button role="tab" aria-selected={tab === 'requirements'} className={tab === 'requirements' ? 'active' : ''} onClick={() => selectTab('requirements')}>Requirements <b>{job.requirement_count}</b></button>
      <button role="tab" aria-selected={tab === 'process'} className={tab === 'process' ? 'active' : ''} onClick={() => selectTab('process')}>Hiring process <b>{job.active_application_count}</b></button>
    </div>
    {tab === 'overview' && <div className="job-overview">
      <JobForm job={job} disabled={saving || archived} onSave={payload => action('', jsonOptions('PATCH', payload))} />
      <aside className="job-overview-summary"><h2>Hiring brief</h2><dl><div><dt>Status</dt><dd>{job.status}</dd></div><div><dt>Department</dt><dd>{job.department || 'Not set'}</dd></div><div><dt>Location</dt><dd>{job.location || 'Not set'}</dd></div><div><dt>Experience</dt><dd>{job.minimum_experience ?? '-'} to {job.maximum_experience ?? '-'} years</dd></div></dl>
        {user.role === 'administrator' && <HiringManagerAssignments key={job.id} jobId={job.id} />}
      </aside>
    </div>}
    {tab === 'requirements' && <section className="detail-card requirements-card">
        <div className="card-heading"><h2>Requirements</h2><span>{job.requirement_count} total</span><button disabled={saving || archived} onClick={() => { setEditingRequirement(null); setAddingRequirement(true); }}>Add requirement</button></div>
        {(addingRequirement || editingRequirement) && <RequirementForm initial={editingRequirement || blankRequirement} onSave={saveRequirement} onCancel={() => { setAddingRequirement(false); setEditingRequirement(null); }} disabled={saving} />}
        <div className="requirement-list">
          {job.requirements.map((requirement, index) => <article key={requirement.id}>
            <div className="requirement-weight"><strong>{Math.round(requirement.normalized_weight * 100)}%</strong><small>weight {requirement.weight}/5</small></div>
            <div><div className="requirement-heading"><span className={requirement.required ? 'required' : 'preferred'}>{requirement.required ? 'Required' : 'Preferred'}</span><small>{requirement.category.replaceAll('_', ' ')}</small></div><h3>{requirement.label}</h3>{requirement.description && <p>{requirement.description}</p>}<small>{requirement.target_value ? `Target: ${requirement.target_value}` : ''}{requirement.minimum_value != null ? ` Minimum: ${requirement.minimum_value}` : ''}</small></div>
            <div className="requirement-actions"><button className="text-button" disabled={saving || archived || index === 0} onClick={() => moveRequirement(index, -1)}>Move up</button><button className="text-button" disabled={saving || archived || index === job.requirements.length - 1} onClick={() => moveRequirement(index, 1)}>Move down</button><button className="text-button" disabled={saving || archived} onClick={() => { setAddingRequirement(false); setEditingRequirement(requirement); }}>Edit</button><button className="danger-text" disabled={saving || archived} onClick={() => setConfirmingRequirement(requirement)}>Remove</button></div>
          </article>)}
          {!job.requirements.length && !addingRequirement && <div className="library-empty"><h2>No requirements yet</h2><p>Add at least one before opening the job.</p></div>}
        </div>
      </section>}
    {tab === 'process' && <JobProcessSummary job={job} />}
  </CandidateShell>;
}
