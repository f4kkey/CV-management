import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, jsonOptions } from './api';

const outcomes = ['active', 'hired', 'rejected', 'withdrawn'];

function outcomeForAction(type) {
  if (type === 'reject') return 'rejected';
  if (type === 'withdraw') return 'withdrawn';
  return type;
}

function timeInStage(value) {
  const days = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86400000));
  if (!days) return 'Today';
  return `${days} day${days === 1 ? '' : 's'}`;
}

function ApplicationHistory({ items }) {
  return <div className="pipeline-history" aria-label="Application history">
    {items.map(item => <div key={item.id}>
      <i aria-hidden="true" />
      <span>
        <strong>{item.event_type === 'moved'
          ? `${item.from_stage_name || 'Created'} to ${item.to_stage_name}`
          : item.event_type.replace(/^./, value => value.toUpperCase())}</strong>
        {item.disposition_reason_name && <small>{item.disposition_reason_name}</small>}
        {item.note && <small>{item.note}</small>}
      </span>
      <time>{new Date(item.changed_at).toLocaleString()}</time>
    </div>)}
    {!items.length && <p>No history recorded.</p>}
  </div>;
}

function ApplicationCard({ application, stages, busy, history, onMove, onAction, onHistory }) {
  const name = application.candidate.full_name || 'Unnamed candidate';
  return <article className="pipeline-card">
    <div className="pipeline-card-top">
      <span className="avatar">{name[0].toUpperCase()}</span>
      <Link to={`/candidates/${application.candidate.id}`}>
        <strong>{name}</strong>
        <small>{application.candidate.current_position || application.candidate.location || 'Position not provided'}</small>
      </Link>
      {application.manual_priority && <b title="Manual priority">P{application.manual_priority}</b>}
    </div>
    <dl className="pipeline-card-meta">
      <div><dt>CV</dt><dd>{application.cv_document
        ? <Link to={`/candidates/${application.candidate.id}?tab=cvs&document=${application.cv_document.id}`}>{application.cv_document.filename}</Link>
        : 'Unavailable'}</dd></div>
      <div><dt>Source</dt><dd>{application.source || 'Not set'}</dd></div>
      <div><dt>Applied</dt><dd>{new Date(application.applied_at).toLocaleDateString()}</dd></div>
      <div><dt>In stage</dt><dd>{timeInStage(application.stage_changed_at)}</dd></div>
    </dl>
    <div className="pipeline-card-actions">
      <select
        aria-label={`Move ${name}`}
        disabled={busy}
        value={application.current_stage.id}
        onChange={event => onMove(application, event.target.value)}
      >
        {stages.map(stage => <option key={stage.id} value={stage.id}>{stage.name}</option>)}
      </select>
      {application.current_stage.kind === 'offer' && <button type="button" disabled={busy} onClick={() => onAction('hire', application)}>Hire</button>}
      <details className="pipeline-card-menu">
        <summary aria-label={`More actions for ${name}`}>More</summary>
        <div>
          <button type="button" onClick={() => onAction('reject', application)}>Reject</button>
          <button type="button" onClick={() => onAction('withdraw', application)}>Withdraw</button>
          <button type="button" onClick={() => onHistory(application.id)}>History</button>
        </div>
      </details>
    </div>
    {history && <ApplicationHistory items={history} />}
  </article>;
}

function CompletedRow({ application, history, onAction, onHistory }) {
  const name = application.candidate.full_name || 'Unnamed candidate';
  return <React.Fragment>
    <div className="completed-row">
      <Link to={`/candidates/${application.candidate.id}`}><strong>{name}</strong><small>{application.candidate.current_position || 'Position not provided'}</small></Link>
      <span><strong>{application.current_stage.name}</strong><small>Last stage</small></span>
      <span><strong>{application.disposition_reason?.name || '-'}</strong><small>Reason</small></span>
      <time>{new Date(application.status_changed_at).toLocaleDateString()}</time>
      <span className="completed-actions"><button className="text-button" type="button" onClick={() => onHistory(application.id)}>History</button><button className="secondary compact" type="button" onClick={() => onAction('reopen', application)}>Reopen</button></span>
    </div>
    {history && <ApplicationHistory items={history} />}
  </React.Fragment>;
}

function StageSettings({ job, stages, busy, onChanged, onError }) {
  const [newStage, setNewStage] = useState('');
  const [editing, setEditing] = useState(null);
  const [name, setName] = useState('');

  async function mutate(path, options) {
    try { await api(path, options); await onChanged(); }
    catch (problem) { onError(problem.message); }
  }

  async function addStage(event) {
    event.preventDefault();
    if (!newStage.trim()) return;
    await mutate(`/jobs/${job.id}/stages`, jsonOptions('POST', { name: newStage.trim(), kind: 'active' }));
    setNewStage('');
  }

  async function saveName(stage) {
    if (!name.trim()) return;
    await mutate(`/jobs/${job.id}/stages/${stage.id}`, jsonOptions('PATCH', { name: name.trim() }));
    setEditing(null);
  }

  async function move(index, offset) {
    const target = index + offset;
    if (target < 0 || target >= stages.length) return;
    const ids = stages.map(stage => stage.id);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    await mutate(`/jobs/${job.id}/stages/order`, jsonOptions('PUT', { stage_ids: ids }));
  }

  return <div className="stage-settings">
    <div className="stage-settings-list">
      {stages.map((stage, index) => <div key={stage.id}>
        {editing === stage.id
          ? <input aria-label={`Rename ${stage.name}`} value={name} onChange={event => setName(event.target.value)} />
          : <span><strong>{stage.name}</strong><small>{stage.is_initial ? 'Initial' : stage.kind === 'offer' ? 'Offer' : `${stage.application_count} active`}</small></span>}
        <span className="stage-settings-actions">
          {editing === stage.id ? <><button className="text-button" type="button" onClick={() => saveName(stage)}>Save</button><button className="text-button" type="button" onClick={() => setEditing(null)}>Cancel</button></> : <button className="text-button" type="button" onClick={() => { setEditing(stage.id); setName(stage.name); }}>Rename</button>}
          <button className="text-button" type="button" aria-label={`Move ${stage.name} left`} disabled={busy || index === 0} onClick={() => move(index, -1)}>Left</button>
          <button className="text-button" type="button" aria-label={`Move ${stage.name} right`} disabled={busy || index === stages.length - 1} onClick={() => move(index, 1)}>Right</button>
          <button className="danger-text" type="button" disabled={busy || stage.is_initial || stage.kind === 'offer'} onClick={() => mutate(`/jobs/${job.id}/stages/${stage.id}`, { method: 'DELETE' })}>Deactivate</button>
        </span>
      </div>)}
    </div>
    <form className="stage-add" onSubmit={addStage}>
      <label>New stage<input value={newStage} onChange={event => setNewStage(event.target.value)} placeholder="e.g. Technical interview" /></label>
      <button disabled={busy || !newStage.trim()}>Add stage</button>
    </form>
  </div>;
}

export function JobProcessSummary({ job }) {
  const [stages, setStages] = useState([]);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  async function loadStages() {
    setLoading(true);
    try {
      setStages(await api(`/jobs/${job.id}/stages`));
      setError('');
    } catch (problem) {
      setError(problem.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadStages(); }, [job.id]);

  return <section className="detail-card process-summary">
    <div className="card-heading process-summary-heading">
      <div><h2>Hiring process</h2><p>These stages define how applications move through this job.</p></div>
      <div><button className="secondary" type="button" onClick={() => setEditing(value => !value)}>{editing ? 'Done' : 'Configure stages'}</button><Link className="button" to={`/pipeline?job=${job.id}`}>Open pipeline</Link></div>
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="loading-row">Loading hiring stages…</div> : <>
      <div className="process-stage-list">
        {stages.map((stage, index) => <React.Fragment key={stage.id}>
          <article><span>{index + 1}</span><div><strong>{stage.name}</strong><small>{stage.is_initial ? 'Entry stage' : stage.kind === 'offer' ? 'Offer stage' : 'Active stage'}</small></div><b>{stage.application_count}</b></article>
          {index < stages.length - 1 && <i className="process-connector" aria-hidden="true" />}
        </React.Fragment>)}
      </div>
      <div className="process-summary-stats"><span><strong>{job.active_application_count}</strong> active applications</span><span><strong>{job.hired_count}</strong> hired</span><span><strong>{stages.length}</strong> stages</span></div>
      {editing && <StageSettings job={job} stages={stages} busy={loading} onChanged={loadStages} onError={setError} />}
    </>}
  </section>;
}

export default function JobApplications({ job, compactHeading = false }) {
  const [data, setData] = useState({ items: [], total: 0 });
  const [stages, setStages] = useState([]);
  const [reasons, setReasons] = useState([]);
  const [query, setQuery] = useState('');
  const [priority, setPriority] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [view, setView] = useState('active');
  const [showAdd, setShowAdd] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [candidateQuery, setCandidateQuery] = useState('');
  const [candidateOptions, setCandidateOptions] = useState([]);
  const [candidate, setCandidate] = useState(null);
  const [documentId, setDocumentId] = useState('');
  const [source, setSource] = useState('');
  const [manualPriority, setManualPriority] = useState('');
  const [history, setHistory] = useState({});
  const [action, setAction] = useState(null);
  const [reasonId, setReasonId] = useState('');
  const [targetStageId, setTargetStageId] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const actionDialog = useRef();

  async function loadStages() {
    const value = await api(`/jobs/${job.id}/stages`);
    setStages(value);
    return value;
  }

  async function load() {
    const params = new URLSearchParams({ page_size: '100', status: view });
    if (query.trim()) params.set('q', query.trim());
    if (priority) params.set('priority', priority);
    if (sourceFilter.trim()) params.set('source', sourceFilter.trim());
    setLoading(true);
    try {
      const [applications] = await Promise.all([
        api(`/jobs/${job.id}/applications?${params}`),
        loadStages(),
      ]);
      setData(applications);
      setError('');
    } catch (problem) { setError(problem.message); }
    finally { setLoading(false); }
  }

  useEffect(() => {
    const timer = setTimeout(load, 150);
    return () => clearTimeout(timer);
  }, [job.id, query, priority, sourceFilter, view]);

  useEffect(() => {
    api('/disposition-reasons').then(setReasons).catch(problem => setError(problem.message));
  }, []);

  useEffect(() => {
    if (!showAdd || !candidateQuery.trim() || candidate) return setCandidateOptions([]);
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ q: candidateQuery.trim(), page_size: '10' });
      api(`/candidates?${params}`, { signal: controller.signal })
        .then(result => setCandidateOptions(result.items))
        .catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); });
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [showAdd, candidateQuery, candidate]);

  useEffect(() => {
    const dialog = actionDialog.current;
    if (!dialog) return;
    if (action && !dialog.open) dialog.showModal();
    if (!action && dialog.open) dialog.close();
  }, [action]);

  async function chooseCandidate(id) {
    try {
      const selected = await api(`/candidates/${id}`);
      setCandidate(selected);
      setDocumentId('');
      setCandidateOptions([]);
      setCandidateQuery(selected.full_name || 'Unnamed candidate');
    } catch (problem) { setError(problem.message); }
  }

  async function createApplication(event) {
    event.preventDefault();
    if (!candidate || !documentId) return;
    setBusy(true);
    try {
      await api(`/jobs/${job.id}/applications`, jsonOptions('POST', {
        candidate_id: candidate.id,
        cv_document_id: documentId,
        source: source.trim() || null,
        manual_priority: manualPriority ? Number(manualPriority) : null,
      }));
      setShowAdd(false); setCandidate(null); setCandidateQuery(''); setDocumentId(''); setSource(''); setManualPriority('');
      setView('active');
      await load();
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }

  async function moveApplication(application, stageId) {
    setBusy(true);
    try {
      await api(`/applications/${application.id}/stage`, jsonOptions('POST', { stage_id: stageId }));
      await load();
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }

  async function openAction(type, application) {
    let availableReasons = reasons;
    const outcome = outcomeForAction(type);
    if (['reject', 'withdraw'].includes(type) && !availableReasons.some(reason => reason.outcome === outcome)) {
      try {
        availableReasons = await api('/disposition-reasons');
        setReasons(availableReasons);
      } catch (problem) {
        setError(problem.message);
        return;
      }
    }
    const filteredReasons = availableReasons.filter(reason => reason.outcome === outcome);
    setAction({ type, application });
    setReasonId(filteredReasons[0]?.id || '');
    setTargetStageId(application.current_stage.id);
    setNote('');
  }

  function closeAction() {
    setAction(null); setReasonId(''); setTargetStageId(''); setNote('');
  }

  async function submitAction(event) {
    event.preventDefault();
    if (!action) return;
    setBusy(true);
    try {
      const path = `/applications/${action.application.id}/${action.type}`;
      const payload = action.type === 'reopen'
        ? { stage_id: targetStageId, note: note.trim() }
        : action.type === 'hire'
          ? { note: note.trim() || null }
          : { reason_id: reasonId, note: note.trim() || null };
      await api(path, jsonOptions('POST', payload));
      closeAction();
      await load();
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }

  async function toggleHistory(applicationId) {
    if (history[applicationId]) {
      setHistory(current => ({ ...current, [applicationId]: null }));
      return;
    }
    try {
      const items = await api(`/applications/${applicationId}/history`);
      setHistory(current => ({ ...current, [applicationId]: items }));
    } catch (problem) { setError(problem.message); }
  }

  const byStage = Object.fromEntries(stages.map(stage => [stage.id, []]));
  data.items.forEach(application => byStage[application.current_stage.id]?.push(application));
  const actionReasons = action ? reasons.filter(reason => reason.outcome === outcomeForAction(action.type)) : [];

  return <section className={`pipeline-workspace${compactHeading ? ' pipeline-workspace-standalone' : ''}`}>
    <div className="pipeline-heading">
      <div><h2>{compactHeading ? 'Applications' : 'Hiring pipeline'}</h2><p>{compactHeading ? 'Move candidates between stages or open their profile for evidence.' : "Move each application through this job's review stages."}</p></div>
      <div>
        <button className="secondary" type="button" onClick={() => setShowSettings(value => !value)}>{showSettings ? 'Close stage settings' : 'Configure stages'}</button>
        <button type="button" disabled={job.status !== 'open'} onClick={() => setShowAdd(value => !value)}>{showAdd ? 'Cancel' : 'Add candidate'}</button>
      </div>
    </div>
    {job.status !== 'open' && <div className="application-note">This job is {job.status}. Existing applications can be processed only while it is open or paused.</div>}
    {error && <div className="error" role="alert">{error}</div>}
    {showSettings && <StageSettings job={job} stages={stages} busy={busy} onChanged={load} onError={setError} />}
    {showAdd && <form className="application-create" onSubmit={createApplication}>
      <label>Candidate<input aria-label="Find candidate" value={candidateQuery} onChange={event => { setCandidateQuery(event.target.value); setCandidate(null); setDocumentId(''); }} placeholder="Search name, email or position" /></label>
      {!!candidateOptions.length && <div className="candidate-options">{candidateOptions.map(item => <button type="button" key={item.id} onClick={() => chooseCandidate(item.id)}><strong>{item.full_name || 'Unnamed candidate'}</strong><small>{item.current_position || item.primary_email || 'No position'}</small></button>)}</div>}
      <label>CV document<select aria-label="CV document" disabled={!candidate} value={documentId} onChange={event => setDocumentId(event.target.value)}><option value="">Choose the CV for this job</option>{candidate?.documents.map(document => <option value={document.id} key={document.id}>{document.filename}</option>)}</select></label>
      <label>Source<input value={source} onChange={event => setSource(event.target.value)} placeholder="Referral, careers page..." /></label>
      <label>Priority<select value={manualPriority} onChange={event => setManualPriority(event.target.value)}><option value="">Not set</option>{[1, 2, 3, 4, 5].map(value => <option value={value} key={value}>{value}</option>)}</select></label>
      <button disabled={busy || !candidate || !documentId}>Create application</button>
    </form>}
    <div className="pipeline-toolbar">
      <div className="pipeline-views" role="tablist" aria-label="Application status">
        {outcomes.map(value => <button role="tab" aria-selected={view === value} className={view === value ? 'active' : ''} key={value} onClick={() => setView(value)}>{value === 'active' ? 'Active' : value[0].toUpperCase() + value.slice(1)}{view === value && <b>{data.total}</b>}</button>)}
      </div>
      <label className="pipeline-search"><span>Search</span><input aria-label="Search applications" value={query} onChange={event => setQuery(event.target.value)} placeholder="Name, email or position" /></label>
      <label><span>Source</span><input aria-label="Filter by source" value={sourceFilter} onChange={event => setSourceFilter(event.target.value)} placeholder="Referral" /></label>
      <label><span>Priority</span><select aria-label="Filter by priority" value={priority} onChange={event => setPriority(event.target.value)}><option value="">All</option>{[1, 2, 3, 4, 5].map(value => <option value={value} key={value}>P{value}</option>)}</select></label>
    </div>
    {loading ? <div className="pipeline-loading" role="status" aria-label="Loading applications"><i /><i /><i /></div>
      : view === 'active' ? <div className="pipeline-board" aria-label="Active application pipeline">
      {stages.map(stage => <section className="pipeline-column" key={stage.id}>
        <header><span><strong>{stage.name}</strong><small>{stage.kind === 'offer' ? 'Offer stage' : `${stage.application_count} active`}</small></span><b>{byStage[stage.id]?.length || 0}</b></header>
        <div>{byStage[stage.id]?.map(application => <ApplicationCard key={application.id} application={application} stages={stages} busy={busy} history={history[application.id]} onMove={moveApplication} onAction={openAction} onHistory={toggleHistory} />)}
          {!byStage[stage.id]?.length && <p className="pipeline-empty">No applications in this stage.</p>}
        </div>
      </section>)}
    </div> : <div className="completed-list">
      <div className="completed-head"><span>Candidate</span><span>Last stage</span><span>Reason</span><span>Completed</span><span>Actions</span></div>
      {data.items.map(application => <CompletedRow key={application.id} application={application} history={history[application.id]} onAction={openAction} onHistory={toggleHistory} />)}
      {!data.items.length && <div className="pipeline-empty-state"><h3>No {view} applications</h3><p>Applications with this outcome will appear here.</p></div>}
    </div>}

    <dialog ref={actionDialog} className="confirm-dialog" onCancel={closeAction} onClick={event => { if (event.target === event.currentTarget) closeAction(); }}>
      {action && <form onSubmit={submitAction}>
        <div className="confirm-dialog-content">
          <h2>{action.type === 'reopen' ? 'Reopen' : action.type === 'hire' ? 'Hire' : action.type === 'reject' ? 'Reject' : 'Withdraw'} {action.application.candidate.full_name || 'candidate'}?</h2>
          {action.type === 'reopen' && <label>Return to stage<select value={targetStageId} onChange={event => setTargetStageId(event.target.value)}>{stages.map(stage => <option value={stage.id} key={stage.id}>{stage.name}</option>)}</select></label>}
          {['reject', 'withdraw'].includes(action.type) && <label>Reason<select value={reasonId} onChange={event => setReasonId(event.target.value)}>{actionReasons.map(reason => <option value={reason.id} key={reason.id}>{reason.name}</option>)}</select></label>}
          <label>{action.type === 'reopen' ? 'Note (required)' : 'Note (optional)'}<textarea value={note} onChange={event => setNote(event.target.value)} placeholder="Add context for the hiring team" /></label>
        </div>
        <div className="confirm-dialog-actions"><button className="secondary" type="button" onClick={closeAction}>Cancel</button><button className={['reject', 'withdraw'].includes(action.type) ? 'danger' : ''} disabled={busy || (action.type === 'reopen' && !note.trim()) || (['reject', 'withdraw'].includes(action.type) && !reasonId)}>{busy ? 'Saving...' : 'Confirm'}</button></div>
      </form>}
    </dialog>
  </section>;
}
