import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import HiringManagerAssignments from '../accounts/HiringManagerAssignments';
import { useWorkspaceSession } from '../../app/auth/SessionWorkspace';
import JobProcessSummary from '../pipeline/JobProcessSummary';
import Icon from '../../shared/ui/Icon';
import JobForm, { employmentLabel } from './JobForm';

const blankRequirement = { category: 'skill', label: '', description: '', required: false };
const categories = {
  skill: 'Skill', work_experience: 'Work experience', education: 'Education',
  language: 'Language', certification: 'Certification', location: 'Location',
  availability: 'Availability', custom: 'Other',
};

function RequirementForm({ initial, onSave, onCancel, disabled }) {
  const [draft, setDraft] = useState(initial);
  useEffect(() => setDraft(initial), [initial]);
  const field = (name, value) => setDraft(current => ({ ...current, [name]: value }));
  return <form className="requirement-form" onSubmit={event => { event.preventDefault(); onSave({
    category: draft.category,
    label: draft.label,
    description: draft.description,
    required: draft.required,
  }); }}>
    <div className="form-grid">
      <label>Category<select value={draft.category} onChange={event => field('category', event.target.value)}>{Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Requirement<input required maxLength={255} value={draft.label} onChange={event => field('label', event.target.value)} placeholder="Python, English, 3 years backend…" /></label>
      <label className="wide-field">Description<textarea maxLength={5000} value={draft.description} onChange={event => field('description', event.target.value)} /></label>
      <label className="check-field"><input type="checkbox" checked={draft.required} onChange={event => field('required', event.target.checked)} /> Required</label>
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
  const tab = (['overview', 'requirements', 'process'].includes(requestedTab) ? requestedTab : requestedTab === 'pipeline' ? 'process' : 'overview');
  const [confirmingRequirement, setConfirmingRequirement] = useState(null);
  const requirementDialog = useRef();

  async function load(signal) {
    try { setJob(await api(`/jobs/${jobId}`, signal ? { signal } : undefined)); setError(''); }
    catch (problem) { if (problem.name !== 'AbortError') setError(problem.message); }
  }
  useEffect(() => {
    const controller = new AbortController();
    setJob(null);
    setError('');
    load(controller.signal);
    return () => controller.abort();
  }, [jobId]);
  useEffect(() => {
    const dialog = requirementDialog.current;
    if (!dialog) return;
    if (confirmingRequirement && !dialog.open) dialog.showModal();
    if (!confirmingRequirement && dialog.open) dialog.close();
  }, [confirmingRequirement]);

  function selectTab(value) {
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

  if (!job) return <CandidateShell><Link className="back-link" to="/jobs"><Icon name="arrowLeft" size={15} /> Jobs</Link>{error ? <div className="error" role="alert">{error}</div> : <div className="loading-line" role="status">Loading job…</div>}</CandidateShell>;
  const archived = job.status === 'archived';
  return <CandidateShell>
    <Link className="back-link" to="/jobs"><Icon name="arrowLeft" size={15} /> Jobs</Link>
    <div className="job-title"><div><span className={`job-status ${job.status}`}>{job.status}</span><h1>{job.title}</h1><p>{[job.department, job.location, employmentLabel(job.employment_type)].filter(Boolean).join(' · ')}</p><div className="job-title-metrics"><span><strong>{job.active_application_count}</strong> active</span><span><strong>{job.application_count}</strong> total applications</span><span><strong>{job.hired_count}</strong> hired</span></div></div><div className="title-actions">
      {job.status !== 'draft' && <Link className="button secondary" to={`/pipeline?job=${job.id}`}>Open pipeline</Link>}
      {job.status === 'draft' && <button disabled={saving} onClick={() => action('/open')}>Open job</button>}
      {job.status === 'open' && <><button className="secondary" disabled={saving} onClick={() => action('/pause')}>Pause</button><button disabled={saving} onClick={() => action('/close')}>Close</button></>}
      {job.status === 'paused' && <><button disabled={saving} onClick={() => action('/open')}>Reopen</button><button className="secondary" disabled={saving} onClick={() => action('/close')}>Close</button></>}
      {job.status === 'closed' && <button disabled={saving} onClick={() => action('/open')}>Reopen</button>}
      {archived ? <button disabled={saving} onClick={() => action('/restore')}>Restore</button> : <button className="danger" disabled={saving} onClick={() => action('/archive')}>Archive</button>}
    </div></div>
    {error && <div className="error" role="alert">{error}</div>}
    {archived && <div className="archive-banner">This job is archived. Restore it before editing.</div>}
    <dialog ref={requirementDialog} className="confirm-dialog" onCancel={() => setConfirmingRequirement(null)} onClick={event => { if (event.target === event.currentTarget) setConfirmingRequirement(null); }}>
      {confirmingRequirement && <><div className="confirm-dialog-content"><h2>Remove {confirmingRequirement.label}?</h2><p>Remove this requirement from the job?</p></div><div className="confirm-dialog-actions"><button className="secondary" autoFocus onClick={() => setConfirmingRequirement(null)}>Cancel</button><button className="danger" onClick={() => removeRequirement(confirmingRequirement)}>Remove requirement</button></div></>}
    </dialog>
    <div className="job-tabs" role="tablist" aria-label="Job workspace">
      <button role="tab" aria-selected={tab === 'overview'} className={tab === 'overview' ? 'active' : ''} onClick={() => selectTab('overview')}>Overview</button>
      <button role="tab" aria-selected={tab === 'requirements'} className={tab === 'requirements' ? 'active' : ''} onClick={() => selectTab('requirements')}>Requirements <b>{job.requirement_count}</b></button>
      <button role="tab" aria-selected={tab === 'process'} className={tab === 'process' ? 'active' : ''} onClick={() => selectTab('process')}>Hiring process <b>{job.active_application_count}</b></button>
    </div>
    {tab === 'overview' && <div className="job-overview">
      <JobForm job={job} saving={saving} readOnly={archived} onSave={payload => action('', jsonOptions('PATCH', payload))} />
      <aside className="job-overview-summary"><h2>Hiring brief</h2><dl><div><dt>Status</dt><dd>{job.status}</dd></div><div><dt>Department</dt><dd>{job.department || 'Not set'}</dd></div><div><dt>Location</dt><dd>{job.location || 'Not set'}</dd></div><div><dt>Experience</dt><dd>{job.minimum_experience ?? '-'} to {job.maximum_experience ?? '-'} years</dd></div></dl>
        {user.role === 'administrator' && <HiringManagerAssignments key={job.id} jobId={job.id} />}
      </aside>
    </div>}
    {tab === 'requirements' && <section className="detail-card requirements-card">
        <div className="card-heading"><h2>Requirements</h2><span>{job.requirement_count} total</span><button disabled={saving || archived} onClick={() => { setEditingRequirement(null); setAddingRequirement(true); }}>Add requirement</button></div>
        {(addingRequirement || editingRequirement) && <RequirementForm initial={editingRequirement || blankRequirement} onSave={saveRequirement} onCancel={() => { setAddingRequirement(false); setEditingRequirement(null); }} disabled={saving} />}
        <div className="requirement-list">
          {job.requirements.map((requirement, index) => <article key={requirement.id}>
            <div><div className="requirement-heading"><span className={requirement.required ? 'required' : 'preferred'}>{requirement.required ? 'Required' : 'Preferred'}</span><small>{categories[requirement.category]}</small></div><h3>{requirement.label}</h3>{requirement.description && <p>{requirement.description}</p>}</div>
            <div className="requirement-actions"><button className="text-button" disabled={saving || archived || index === 0} onClick={() => moveRequirement(index, -1)}>Move up</button><button className="text-button" disabled={saving || archived || index === job.requirements.length - 1} onClick={() => moveRequirement(index, 1)}>Move down</button><button className="text-button" disabled={saving || archived} onClick={() => { setAddingRequirement(false); setEditingRequirement(requirement); }}>Edit</button><button className="danger-text" disabled={saving || archived} onClick={() => setConfirmingRequirement(requirement)}>Remove</button></div>
          </article>)}
          {!job.requirements.length && !addingRequirement && <div className="library-empty"><h2>No requirements yet</h2></div>}
        </div>
      </section>}
    {tab === 'process' && <JobProcessSummary job={job} />}
  </CandidateShell>;
}
