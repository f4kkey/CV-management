import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import HiringManagerAssignments from '../accounts/HiringManagerAssignments';
import { useWorkspaceSession } from '../../app/auth/SessionWorkspace';
import JobProcessSummary from '../pipeline/JobProcessSummary';
import Icon from '../../shared/ui/Icon';
import JobForm, { employmentLabel } from './JobForm';
import RequirementFields, { blankRequirement, categories } from './RequirementFields';

function RequirementForm({ initial, onSave, onCancel, disabled }) {
  const [draft, setDraft] = useState(initial);
  useEffect(() => setDraft(initial), [initial]);
  return <form className="requirement-form" onSubmit={event => { event.preventDefault(); onSave({
    category: draft.category,
    label: draft.label,
    description: draft.description,
    required: draft.required,
  }); }}>
    <RequirementFields draft={draft} onChange={setDraft} />
    <div className="editor-actions"><button className="secondary" type="button" onClick={onCancel}>Cancel</button><button disabled={disabled}>Save requirement</button></div>
  </form>;
}

export default function JobDetailPage() {
  const { jobId } = useParams();
  return <JobWorkspace key={jobId} jobId={jobId} />;
}

function JobWorkspace({ jobId }) {
  const { user } = useWorkspaceSession();
  const [searchParams, setSearchParams] = useSearchParams();
  const [job, setJob] = useState(null);
  const [editingJob, setEditingJob] = useState(false);
  const [editingRequirement, setEditingRequirement] = useState(null);
  const [addingRequirement, setAddingRequirement] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const requestedTab = searchParams.get('tab');
  const tab = ['process', 'pipeline'].includes(requestedTab) ? 'process' : 'overview';
  const manageRequirements = requestedTab === 'requirements';
  const [confirmingRequirement, setConfirmingRequirement] = useState(null);
  const requirementDialog = useRef();
  const scope = useRef(null);

  async function load(signal) {
    try { setJob(await api(`/jobs/${jobId}`, signal ? { signal } : undefined)); setError(''); }
    catch (problem) { if (problem.name !== 'AbortError') setError(problem.message); }
  }
  useEffect(() => {
    const controller = new AbortController();
    scope.current = controller;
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
    try {
      setJob(await api(`/jobs/${jobId}${path}`, { ...options, signal: scope.current?.signal }));
      setError('');
      return true;
    } catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  async function saveRequirement(payload) {
    setSaving(true);
    const path = editingRequirement ? `/requirements/${editingRequirement.id}` : '/requirements';
    const method = editingRequirement ? 'PATCH' : 'POST';
    try {
      await api(`/jobs/${jobId}${path}`, { ...jsonOptions(method, payload), signal: scope.current?.signal });
      setAddingRequirement(false); setEditingRequirement(null); await load(scope.current?.signal);
    } catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  async function removeRequirement(requirement) {
    setConfirmingRequirement(null);
    setSaving(true);
    try { await api(`/jobs/${jobId}/requirements/${requirement.id}`, { method: 'DELETE', signal: scope.current?.signal }); await load(scope.current?.signal); }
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
    <div className="job-title">
      <div>
        <div className="job-title-line"><h1>{job.title}</h1><span className={`job-status ${job.status}`}>{job.status}</span></div>
        <p>{[job.department, job.location, employmentLabel(job.employment_type)].filter(Boolean).join(' · ')}</p>
      </div>
      <div className="title-actions">
        {job.status === 'draft'
          ? <button disabled={saving} onClick={() => action('/open')}>Open job</button>
          : <Link className="button" to={`/pipeline?job=${job.id}`}>Open pipeline</Link>}
        {!archived && !editingJob && <button className="secondary" onClick={() => {
          selectTab('overview'); setEditingJob(true);
        }}>Edit job</button>}
        <details className="workspace-menu">
          <summary aria-label="Job actions">⋯</summary>
          <div>
            {job.status === 'open' && <button disabled={saving} onClick={() => action('/pause')}>Pause</button>}
            {['paused', 'closed'].includes(job.status) && <button disabled={saving} onClick={() => action('/open')}>Reopen</button>}
            {['open', 'paused'].includes(job.status) && <button disabled={saving} onClick={() => action('/close')}>Close</button>}
            {archived ? <button disabled={saving} onClick={() => action('/restore')}>Restore</button>
              : <button className="danger-text" disabled={saving} onClick={() => action('/archive')}>Archive</button>}
          </div>
        </details>
      </div>
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    {archived && <div className="archive-banner">This job is archived. Restore it before editing.</div>}
    <dialog ref={requirementDialog} className="confirm-dialog" onCancel={() => setConfirmingRequirement(null)} onClick={event => { if (event.target === event.currentTarget) setConfirmingRequirement(null); }}>
      {confirmingRequirement && <><div className="confirm-dialog-content"><h2>Remove {confirmingRequirement.label}?</h2><p>Remove this requirement from the job?</p></div><div className="confirm-dialog-actions"><button className="secondary" autoFocus onClick={() => setConfirmingRequirement(null)}>Cancel</button><button className="danger" onClick={() => removeRequirement(confirmingRequirement)}>Remove requirement</button></div></>}
    </dialog>
    <div className="job-tabs" role="tablist" aria-label="Job workspace">
      <button role="tab" aria-selected={tab === 'overview'} className={tab === 'overview' ? 'active' : ''} onClick={() => selectTab('overview')}>Overview</button>
      <button role="tab" aria-selected={tab === 'process'} className={tab === 'process' ? 'active' : ''} onClick={() => selectTab('process')}>Hiring process</button>
    </div>
    {tab === 'overview' && <div className="job-brief">
      {editingJob && !archived
        ? <JobForm job={job} saving={saving} onCancel={() => setEditingJob(false)} onSave={async payload => {
          if (await action('', jsonOptions('PATCH', payload))) setEditingJob(false);
        }} />
        : <section><h2>Description</h2><p className="job-description">{job.description || 'No description yet.'}</p></section>}
      {['open', 'paused'].includes(job.status) && Boolean(job.stage_counts?.length) &&
        <section><h2>Applications by step</h2>
          <nav className="job-step-links" aria-label="Applications by step">
            {job.stage_counts.map(stage => <Link key={stage.id}
              to={'/pipeline?' + new URLSearchParams({ job: job.id, stage: stage.id })}>{stage.name} <span>{stage.count}</span></Link>)}
          </nav>
        </section>}
      <section className="requirements-card">
        <header className="job-brief-heading">
          <h2>Requirements</h2>
          {!archived && <button type="button" className="secondary compact" onClick={() => {
            setAddingRequirement(false); setEditingRequirement(null);
            selectTab(manageRequirements ? 'overview' : 'requirements');
          }}>{manageRequirements ? 'Done' : 'Manage requirements'}</button>}
        </header>
        {(job.minimum_experience != null || job.maximum_experience != null) && <p className="job-experience">
          {job.minimum_experience == null ? `Up to ${job.maximum_experience}`
            : job.maximum_experience == null ? `At least ${job.minimum_experience}`
              : `${job.minimum_experience}–${job.maximum_experience}`} years of experience
        </p>}
        {manageRequirements && !archived && <button className="text-button" disabled={saving}
          onClick={() => { setEditingRequirement(null); setAddingRequirement(true); }}>Add requirement</button>}
        {manageRequirements && (addingRequirement || editingRequirement) &&
          <RequirementForm initial={editingRequirement || blankRequirement} onSave={saveRequirement}
            onCancel={() => { setAddingRequirement(false); setEditingRequirement(null); }} disabled={saving} />}
        <div className="requirement-list">
          {job.requirements.map((requirement, index) => <article key={requirement.id} className="requirement-brief-row">
            <div><h3>{requirement.label}</h3>{requirement.description && <p>{requirement.description}</p>}
              {manageRequirements && <small>{categories[requirement.category]}</small>}
            </div>
            <div className="requirement-heading">
              <span className={requirement.required ? 'required' : 'preferred'}>{requirement.required ? 'Required' : 'Preferred'}</span>
            </div>
            {manageRequirements && !archived && <div className="requirement-actions"><button className="text-button" disabled={saving || archived || index === 0} onClick={() => moveRequirement(index, -1)}>Move up</button><button className="text-button" disabled={saving || archived || index === job.requirements.length - 1} onClick={() => moveRequirement(index, 1)}>Move down</button><button className="text-button" disabled={saving || archived} onClick={() => { setAddingRequirement(false); setEditingRequirement(requirement); }}>Edit</button><button className="danger-text" disabled={saving || archived} onClick={() => setConfirmingRequirement(requirement)}>Remove</button></div>}
          </article>)}
          {!job.requirements.length && !addingRequirement && <p>No requirements yet.</p>}
        </div>
      </section>
      {user.role === 'administrator' && <section><HiringManagerAssignments jobId={job.id} /></section>}
    </div>}
    {tab === 'process' && <JobProcessSummary job={job} />}
  </CandidateShell>;
}
