import React, { useEffect, useRef, useState } from 'react';
import { api, jsonOptions } from '../../shared/api/api';
import { useSearchParams } from 'react-router-dom';
import PipelineBoard from './PipelineBoard';
import ApplicationTable from './ApplicationTable';
import ApplicationInspector from './ApplicationInspector';
import BulkStageDialog from './BulkStageDialog';
import ChangeCvDialog from './ChangeCvDialog';
import StageSettings from './StageSettings';

const outcomes = ['active', 'hired', 'rejected', 'withdrawn', 'all'];

function outcomeForAction(type) {
  if (type === 'reject') return 'rejected';
  if (type === 'withdraw') return 'withdrawn';
  return type;
}

export default function JobApplications({ job, compactHeading = false }) {
  const [data, setData] = useState({ items: [], total: 0 });
  const [stages, setStages] = useState([]);
  const [reasons, setReasons] = useState([]);
  const [params, setParams] = useSearchParams();
  const pendingParams = useRef(params);
  useEffect(() => { pendingParams.current = params; }, [params]);
  const query = params.get('q') || '';
  const priority = ['1', '2', '3', '4', '5'].includes(params.get('priority')) ? params.get('priority') : '';
  const sourceFilter = params.get('source') || '';
  const view = outcomes.includes(params.get('status')) ? params.get('status') : 'active';
  const layout = params.get('layout') === 'list' ? 'list' : 'board';
  const stageFilter = params.get('stage') || '';
  const sort = ['stage_changed_at', 'applied_at', 'priority', 'stage', 'status'].includes(params.get('sort')) ? params.get('sort') : 'stage_changed_at';
  const requestedPage = Number(params.get('page') || 1);
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const [selected, setSelected] = useState({});
  const [bulkOpen, setBulkOpen] = useState(false);
  const [inspectedId, setInspectedId] = useState(null);
  const [notice, setNotice] = useState('');
  const loadRequest = useRef(null);
  const canProcess = ['open', 'paused'].includes(job.status);

  function updateFilters(patch) {
    setSelected({});
    setInspectedId(null);
    setFocusedId(null);
    if (!Object.hasOwn(patch, 'layout')) setLoading(true);
    setNotice('');
    const next = new URLSearchParams(pendingParams.current);
    next.set('page', '1');
    Object.entries(patch).forEach(([key, value]) => value ? next.set(key, String(value)) : next.delete(key));
    pendingParams.current = next;
    setParams(next, { replace: true });
  }
  const setQuery = value => updateFilters({ q: value });
  const setPriority = value => updateFilters({ priority: value });
  const setSourceFilter = value => updateFilters({ source: value });
  const setView = value => updateFilters({ status: value });

  const [showAdd, setShowAdd] = useState(false);
  const [duplicateId, setDuplicateId] = useState(null);
  const [focusedId, setFocusedId] = useState(null);
  const [cvEdit, setCvEdit] = useState(null);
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

  async function load() {
    loadRequest.current?.abort();
    const controller = new AbortController();
    loadRequest.current = controller;
    const filters = new URLSearchParams({ page_size: '25', page: String(page), sort });
    if (view !== 'all') filters.set('status', view);
    if (query.trim()) filters.set('q', query.trim());
    if (priority) filters.set('priority', priority);
    if (sourceFilter.trim()) filters.set('source', sourceFilter.trim());
    if (stageFilter) filters.set('stage_id', stageFilter);
    setLoading(true);
    setSelected({});
    try {
      const [applications, currentStages] = await Promise.all([
        focusedId
          ? api('/applications/' + focusedId, { signal: controller.signal }).then(item => ({
            items: item.job.id === job.id && (view === 'all' || item.status === view) ? [item] : [],
            total: item.job.id === job.id && (view === 'all' || item.status === view) ? 1 : 0,
          }))
          : api('/jobs/' + job.id + '/applications?' + filters, { signal: controller.signal }),
        api('/jobs/' + job.id + '/stages', { signal: controller.signal }),
      ]);
      if (controller.signal.aborted) return;
      const lastPage = Math.max(1, Math.ceil(applications.total / 25));
      if (!focusedId && page > lastPage) {
        updateFilters({ page: lastPage });
        return;
      }
      setStages(currentStages);
      setData(applications);
      setError('');
    } catch (problem) {
      if (problem.name !== 'AbortError') setError(problem.message);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    const timer = setTimeout(load, 150);
    return () => { clearTimeout(timer); loadRequest.current?.abort(); };
  }, [job.id, query, priority, sourceFilter, view, stageFilter, sort, page, focusedId]);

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
    setDuplicateId(null);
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
    setDuplicateId(null);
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
      if (focusedId) setFocusedId(null);
      else await load();
    } catch (problem) {
      if (problem.detail?.code === 'duplicate_application') {
        setDuplicateId(problem.detail.application_id);
        setError('');
      } else setError(problem.message);
    }
    finally { setBusy(false); }
  }

  async function openExistingApplication() {
    setBusy(true);
    try {
      const existing = await api(`/applications/${duplicateId}`);
      setView(existing.status);
      setFocusedId(existing.id);
      setShowAdd(false);
      setCandidate(null);
      setCandidateQuery('');
      setDocumentId('');
      setDuplicateId(null);
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }

  async function moveApplication(application, stageId) {
    if (busy || !canProcess) return;
    setBusy(true);
    try {
      await api(`/applications/${application.id}/stage`, jsonOptions('POST', { stage_id: stageId }));
      await load();
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }

  async function openAction(type, application) {
    if (type === 'change-cv') {
      setCvEdit(application);
      return;
    }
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
      const updated = await api(path, jsonOptions('POST', payload));
      closeAction();
      if (focusedId && updated.status !== view) setView(updated.status);
      else await load();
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

  async function moveSelected(stageId, note) {
    if (busy || !Object.keys(selected).length) return;
    setBusy(true);
    setError('');
    try {
      const result = await api('/jobs/' + job.id + '/applications/bulk-stage', jsonOptions('POST', {
        application_ids: Object.keys(selected),
        expected_stage_ids: selected,
        stage_id: stageId,
        note: note.trim() || null,
      }));
      setBulkOpen(false);
      await load();
      setNotice(result.updated_count + ' moved · ' + result.unchanged_count + ' already in this stage');
    } catch (problem) { setError(problem.message); }
    finally { setBusy(false); }
  }
  const inspected = data.items.find(item => item.id === inspectedId);
  const selectionCount = Object.keys(selected).length;
  const actionReasons = action ? reasons.filter(reason => reason.outcome === outcomeForAction(action.type)) : [];

  return <section className={`pipeline-workspace${compactHeading ? ' pipeline-workspace-standalone' : ''}`}>
    <div className="pipeline-heading">
      <div><h2>{compactHeading ? 'Applications' : 'Hiring pipeline'}</h2></div>
      <div>
        <button className="secondary" type="button" onClick={() => setShowSettings(value => !value)}>{showSettings ? 'Close stage settings' : 'Configure stages'}</button>
        <button type="button" disabled={job.status !== 'open'} onClick={() => { setShowAdd(value => !value); setDuplicateId(null); }}>{showAdd ? 'Cancel' : 'Add candidate'}</button>
      </div>
    </div>
    {job.status !== 'open' && <div className="application-note">This job is {job.status}. Existing applications can be processed only while it is open or paused.</div>}
    {error && !bulkOpen && <div className="error" role="alert">{error}</div>}
    {showSettings && <StageSettings job={job} stages={stages} busy={busy} onChanged={load} onError={setError} />}
    {showAdd && <form className="application-create" onSubmit={createApplication}>
      <label>Candidate<input aria-label="Find candidate" value={candidateQuery} onChange={event => { setCandidateQuery(event.target.value); setCandidate(null); setDocumentId(''); setDuplicateId(null); }} placeholder="Search name, email or position" /></label>
      {!!candidateOptions.length && <div className="candidate-options">{candidateOptions.map(item => <button type="button" key={item.id} onClick={() => chooseCandidate(item.id)}><strong>{item.full_name || 'Unnamed candidate'}</strong><small>{item.current_position || item.primary_email || 'No position'}</small></button>)}</div>}
      <label>CV document<select aria-label="CV document" disabled={!candidate} value={documentId} onChange={event => setDocumentId(event.target.value)}><option value="">Choose the CV for this job</option>{candidate?.documents.map(document => <option value={document.id} key={document.id}>{document.filename}</option>)}</select></label>
      <label>Source<input value={source} onChange={event => setSource(event.target.value)} placeholder="Referral, careers page..." /></label>
      <label>Priority<select value={manualPriority} onChange={event => setManualPriority(event.target.value)}><option value="">Not set</option>{[1, 2, 3, 4, 5].map(value => <option value={value} key={value}>{value}</option>)}</select></label>
      <button disabled={busy || !candidate || !documentId}>Create application</button>
      {duplicateId && <p className="application-note" role="status">
        This candidate already has an application for this job.{' '}
        <button type="button" className="text-button" disabled={busy} onClick={openExistingApplication}>Open existing application</button>
      </p>}
    </form>}
    {focusedId && <div className="application-note">
      Showing the existing application.{' '}
      <button type="button" className="text-button" onClick={() => setFocusedId(null)}>Show all applications</button>
    </div>}
    <div className="pipeline-controls">
      <div className="pipeline-views" role="tablist" aria-label="Application status">
        {outcomes.map(value => <button role="tab" aria-selected={view === value}
          disabled={busy} className={view === value ? 'active' : ''} key={value}
          onClick={() => setView(value)}>
          {value === 'all' ? 'All outcomes' : value[0].toUpperCase() + value.slice(1)}
          {view === value && <b>{data.total}</b>}
        </button>)}
      </div>
      <div className="pipeline-layout-toggle" role="group" aria-label="Application view">
        <button type="button" disabled={busy || view !== 'active'} aria-pressed={layout === 'board' && view === 'active'} onClick={() => updateFilters({ layout: 'board', page })}>Kanban</button>
        <button type="button" disabled={busy} aria-pressed={layout === 'list' || view !== 'active'} onClick={() => updateFilters({ layout: 'list', page })}>List</button>
      </div>
    </div>
    <div className="pipeline-toolbar">
      <label className="pipeline-search"><span>Search</span><input aria-label="Search applications" disabled={busy} value={query}
        onChange={event => setQuery(event.target.value)} placeholder="Name, email or position" /></label>
      <label><span>Stage</span><select aria-label="Filter by stage" disabled={busy} value={stageFilter}
        onChange={event => updateFilters({ stage: event.target.value })}>
        <option value="">All stages</option>
        {stages.map(stage => <option key={stage.id} value={stage.id}>{stage.name}</option>)}
      </select></label>
      <label><span>Sort</span><select aria-label="Sort applications" disabled={busy} value={sort} onChange={event => updateFilters({ sort: event.target.value })}>
        <option value="stage_changed_at">Recently moved</option><option value="applied_at">Recently applied</option>
        <option value="stage">Stage order</option><option value="priority">Priority</option><option value="status">Status</option>
      </select></label>
      <details className="pipeline-extra-filters"><summary>More filters</summary><div>
        <label>Source<input aria-label="Filter by source" disabled={busy} value={sourceFilter} onChange={event => setSourceFilter(event.target.value)} placeholder="Referral" /></label>
        <label>Priority<select aria-label="Filter by priority" disabled={busy} value={priority} onChange={event => setPriority(event.target.value)}>
          <option value="">All</option>{[1, 2, 3, 4, 5].map(value => <option value={value} key={value}>P{value}</option>)}
        </select></label>
        {!!(query || priority || sourceFilter || stageFilter) && <button type="button" className="text-button"
          onClick={() => updateFilters({ q: '', source: '', priority: '', stage: '' })}>Clear filters</button>}
      </div></details>
    </div>
    {notice && <p className="application-notice" role="status">{notice}</p>}
    {selectionCount > 0 && <div className="pipeline-bulk-actions" aria-label="Selected applications">
      <strong>{selectionCount} selected on this page</strong>
      <button type="button" disabled={busy || loading || !canProcess} onClick={() => { setError(''); setBulkOpen(true); }}>Move to stage</button>
      <button type="button" className="text-button" disabled={busy} onClick={() => setSelected({})}>Clear selection</button>
    </div>}
    {loading ? <div className="pipeline-loading" role="status" aria-label="Loading applications"><i /><i /><i /></div>
      : <div className={inspected ? 'pipeline-results pipeline-results-with-inspector' : 'pipeline-results'}>
        <div>
          {layout === 'board' && view === 'active'
            ? <PipelineBoard stages={stages} stageFilter={stageFilter}
                applications={data.items} busy={busy} history={history}
                onMove={moveApplication} onAction={openAction} onHistory={toggleHistory} />
            : <ApplicationTable applications={data.items} stages={stages} selected={selected} busy={busy}
                canProcess={canProcess} history={history} onSelectionChange={setSelected}
                onInspect={setInspectedId} onMove={moveApplication} onAction={openAction} onHistory={toggleHistory} />}
          <div className="pagination pipeline-pagination">
            <span>{data.total ? ((page - 1) * 25 + 1) + '–' + Math.min(page * 25, data.total) : '0'} of {data.total} applications</span>
            <button type="button" className="secondary" disabled={busy || page === 1} onClick={() => updateFilters({ page: page - 1 })}>Previous</button>
            <span>Page {page}</span>
            <button type="button" className="secondary" disabled={busy || page * 25 >= data.total}
              onClick={() => updateFilters({ page: page + 1 })}>Next</button>
          </div>
        </div>
        {inspected && <ApplicationInspector application={inspected} onClose={() => setInspectedId(null)} />}
      </div>}
    {bulkOpen && <BulkStageDialog count={selectionCount} job={job} stages={stages} busy={busy} error={error}
      onSubmit={moveSelected} onClose={() => setBulkOpen(false)}
      onReload={() => { setBulkOpen(false); load(); }} />}

    {cvEdit && <ChangeCvDialog application={cvEdit} onClose={() => setCvEdit(null)} onSaved={saved => {
      setCvEdit(null);
      setData(current => ({ ...current, items: current.items.map(item => item.id === saved.id ? saved : item) }));
      if (history[saved.id]) {
        api(`/applications/${saved.id}/history`)
          .then(items => setHistory(current => ({ ...current, [saved.id]: items })))
          .catch(problem => setError(problem.message));
      }
    }} />}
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
