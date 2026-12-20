import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import { useApiRead as usePipelineData } from '../../shared/api/useApiRead';
import { candidateName, PageCheckbox } from './StageSelection';
import Icon from '../../shared/ui/Icon';
import BulkStageDialog from './BulkStageDialog';
import ApplicationInspector from './ApplicationInspector';
import ChangeCvDialog from './ChangeCvDialog';
import ApplicationHistory from './ApplicationHistory';

export { usePipelineData };

const outcomes = ['hired', 'rejected', 'withdrawn'];
const completed = 'completed';

export function StageNavigation({ stages, selected, onSelect, disabled }) {
  const active = useRef(null);
  useEffect(() => {
    active.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [selected]);

  return <nav className="stage-navigation" aria-label="Hiring steps">
    {[...stages, { id: completed, name: 'Completed' }].map(stage =>
      <button key={stage.id} type="button" aria-pressed={selected === stage.id}
        ref={selected === stage.id ? active : undefined} disabled={disabled} onClick={() => onSelect(stage.id)}>
        {stage.name}{stage.application_count != null && <span className="stage-count">{stage.application_count}</span>}
      </button>)}
  </nav>;
}

function History({ id, revision }) {
  const result = usePipelineData('/applications/' + id + '/history', revision);
  if (result?.error) return <p role="alert" className="error">{result.error.message}</p>;
  return result?.data ? <ApplicationHistory items={result.data} /> : <p role="status">Loading activity…</p>;
}

function OutcomeDialog({ action, application, count, stages, onClose, onSubmit, busy, error }) {
  const dialog = useRef(null);
  const outcome = action === 'reject' ? 'rejected' : 'withdrawn';
  const requiresReason = ['reject', 'withdraw'].includes(action);
  const reasons = usePipelineData(requiresReason ? '/disposition-reasons?outcome=' + outcome : null);
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog ref={dialog} className="confirm-dialog" aria-labelledby="pipeline-outcome-title"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <form onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      const note = String(fields.get('note') || '').trim();
      onSubmit(action === 'reopen' ? { stage_id: fields.get('stage'), note }
        : requiresReason ? { reason_id: fields.get('reason'), note: note || null } : { note: note || null });
    }}>
      <div className="confirm-dialog-content">
        <h2 id="pipeline-outcome-title">{action[0].toUpperCase() + action.slice(1)} {count
          ? count + (count === 1 ? ' application' : ' applications')
          : candidateName(application.candidate)}?</h2>
        {action === 'reopen' && <label>Return to step
          <select name="stage" required defaultValue={stages.some(stage => stage.id === application.current_stage.id)
            ? application.current_stage.id : stages[0]?.id || ''}>
            {stages.map(stage => <option key={stage.id} value={stage.id}>{stage.name}</option>)}
          </select>
        </label>}
        {requiresReason && <label>Reason<select name="reason" required defaultValue="">
          <option value="">Choose a reason</option>
          {reasons?.data?.filter(item => item.outcome === outcome).map(reason => <option key={reason.id} value={reason.id}>{reason.name}</option>)}
        </select></label>}
        {reasons?.error && <p className="error" role="alert">{reasons.error.message}</p>}
        {!count && <label>Note{action === 'reopen' ? ' (required)' : ' (optional)'}
          <textarea name="note" maxLength={2000} required={action === 'reopen'} /></label>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      <div className="confirm-dialog-actions">
        <button type="button" className="secondary" onClick={onClose} disabled={busy}>Cancel</button>
        <button disabled={busy || (requiresReason && !reasons?.data?.length) || (action === 'reopen' && !stages.length)}>Confirm</button>
      </div>
    </form>
  </dialog>;
}

function orderedStages(items) {
  const group = stage => stage.is_initial ? 0 : stage.kind === 'offer' ? 2 : 1;
  return [...items].filter(stage => stage.active !== false)
    .sort((a, b) => group(a) - group(b) || a.position - b.position);
}

export default function JobApplications({ job, onChanged }) {
  const [params, setParams] = useSearchParams();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const intake = useLocation().state?.intake;
  const [notice, setNotice] = useState(() => intake
    ? { text: `${intake.count} ${intake.count === 1 ? 'candidate' : 'candidates'} added to ${intake.stage}.` }
    : null);
  const [selected, setSelected] = useState(new Map());
  const [bulkAction, setBulkAction] = useState(null);
  const [bulkError, setBulkError] = useState('');
  const [problem, setProblem] = useState('');
  const [outcomeAction, setOutcomeAction] = useState(null);
  const [cvEdit, setCvEdit] = useState(null);
  const mutation = useRef(null);
  useEffect(() => () => mutation.current?.abort(), []);
  const selectedRow = useRef(null);
  const returningToList = useRef(false);
  const id = params.get('application');
  const stageResult = usePipelineData('/jobs/' + job.id + '/stages', revision);
  const detailResult = usePipelineData(id ? '/applications/' + encodeURIComponent(id) : null, revision);
  const application = detailResult?.data?.job.id === job.id ? detailResult.data : null;
  const stages = orderedStages(stageResult?.data || []);
  const initial = stages.find(stage => stage.is_initial) || stages[0];
  const canProcess = ['open', 'paused'].includes(job.status);
  const requestStatus = params.get('status');
  const requestedStage = params.get('stage');
  const openStage = application ? (application.status === 'active' ? application.current_stage.id : completed)
    : requestedStage === completed || outcomes.includes(requestStatus) ? completed
      : stages.find(stage => stage.id === requestedStage)?.id || (canProcess ? initial?.id : completed);
  const outcome = outcomes.includes(requestStatus) ? requestStatus : completed;
  const page = Math.max(1, Number.parseInt(params.get('page'), 10) || 1);
  const query = params.get('q') || '';
  const filters = new URLSearchParams({ page: String(page), page_size: '25' });
  if (openStage === completed) filters.set('status', outcome);
  else if (openStage) { filters.set('stage_id', openStage); filters.set('status', 'active'); }
  if (query.trim()) filters.set('q', query.trim());
  const list = usePipelineData(openStage ? '/jobs/' + job.id + '/applications?' + filters : null, revision);
  const pages = Math.max(1, Math.ceil((list?.data?.total || 0) / 25));
  const stageIndex = stages.findIndex(stage => stage.id === application?.current_stage.id);
  const next = stageIndex >= 0 ? stages[stageIndex + 1] : null;

  function change(values) {
    setParams(current => {
      const updated = new URLSearchParams(current);
      updated.delete('layout');
      for (const [key, value] of Object.entries(values)) {
        if (value == null || value === '') updated.delete(key);
        else updated.set(key, value);
      }
      return updated;
    }, { replace: true });
  }

  useEffect(() => {
    if (list?.data && page > pages) change({ page: pages });
  }, [list, page, pages]);

  useLayoutEffect(() => {
    if (id || !returningToList.current) return;
    returningToList.current = false;
    selectedRow.current?.focus();
  }, [id]);

  function open(id) {
    setProblem('');
    change({ application: id, add: null, candidate: null, cv: null });
  }

  function selectStage(stage) {
    setNotice(null); setProblem('');
    change({ stage, page: null, status: null, q: null, application: null, add: null, candidate: null, cv: null });
  }

  function refresh() {
    setRevision(value => value + 1);
    onChanged?.();
  }

  useEffect(() => {
    setSelected(new Map());
    setBulkAction(null);
    setBulkError('');
  }, [openStage, query, revision]);

  const rows = list?.data?.items || [];
  const canSelect = canProcess && Boolean(openStage) && openStage !== completed;
  const selectable = rows.filter(item => item.status === 'active');
  const selectedOnPage = selectable.filter(item => selected.has(item.id)).length;

  function toggleRows(items, clear) {
    setSelected(current => {
      const updated = new Map(current);
      for (const item of items) {
        if (clear) updated.delete(item.id);
        else if (updated.size < 100) updated.set(item.id, item.current_stage.id);
      }
      return updated;
    });
  }

  async function updateSelected(stageId, outcome, reasonId) {
    if (mutation.current || !selected.size) return;
    const controller = new AbortController();
    mutation.current = controller;
    setBusy(true);
    setBulkError('');
    try {
      const selection = {
        application_ids: [...selected.keys()],
        expected_stage_ids: Object.fromEntries(selected),
      };
      const operation = outcome ? 'bulk-outcome' : 'bulk-stage';
      const payload = outcome ? { ...selection, outcome, reason_id: reasonId } : { ...selection, stage_id: stageId };
      const result = await api('/jobs/' + job.id + '/applications/' + operation, {
        ...jsonOptions('POST', payload), signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setBulkAction(null);
      setSelected(new Map());
      change({ application: null, stage: openStage });
      const destination = stages.find(stage => stage.id === stageId);
      const count = result.updated_count;
      const label = count === 1 ? 'application' : 'applications';
      setNotice(outcome
        ? { text: count + ' ' + label + ' marked ' + outcome + '.', destination: completed }
        : { text: count + ' ' + label + ' moved to ' + destination.name + '.', destination: destination.id });
      refresh();
    } catch (error) {
      if (!controller.signal.aborted) setBulkError(error.message);
    } finally {
      mutation.current = null;
      setBusy(false);
    }
  }

  async function update(action, payload) {
    if (mutation.current) return;
    const controller = new AbortController();
    mutation.current = controller;
    setBusy(true); setProblem('');
    try {
      const item = await api('/applications/' + application.id + '/' + action, { ...jsonOptions('POST', payload), signal: controller.signal });
      if (controller.signal.aborted) return;
      setOutcomeAction(null);
      const destination = item.status === 'active' ? item.current_stage.id : completed;
      setNotice({ text: item.status === 'active' ? 'Moved to ' + item.current_stage.name + '.' : 'Application marked ' + item.status + '.', destination });
      change({ application: null, stage: openStage });
      refresh();
    } catch (error) {
      if (!controller.signal.aborted) {
        setProblem(error.message);
        if (error.status === 409) refresh();
      }
    } finally { mutation.current = null; setBusy(false); }
  }

  const displayList = <div className="stage-list">
    {openStage === completed && <label>Outcome<select value={outcome} onChange={event => change({ stage: completed, status: event.target.value, application: null, page: null })}>
      <option value={completed}>All completed</option>
      {outcomes.map(value => <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>)}
    </select></label>}
    <label className="search-control"><Icon name="search" /><span className="sr-only">Search this step</span>
      <input disabled={busy} value={query} onChange={event => change({ q: event.target.value, page: null })} placeholder="Search name or email" />
    </label>
    {(!list || list.revision !== revision) && <p role="status">Loading applications…</p>}
    {list?.error && <p className="error" role="alert">{list.error.message} <button className="text-button" onClick={refresh}>Retry</button></p>}
    {rows.length > 0 && <div className="stage-list-heading">
      {canSelect && <PageCheckbox count={selectedOnPage} total={selectable.length} disabled={busy || list.revision !== revision}
        onChange={() => toggleRows(selectable, selectedOnPage === selectable.length)} />}
      <div className="stage-row-columns" aria-hidden="true"><strong>Candidate</strong><strong>Contact</strong>
        <strong>Location</strong><strong>{openStage === completed ? 'Outcome' : 'Source'}</strong></div>
    </div>}
    {list?.data && <ul className="stage-people pipeline-people">{rows.map(item => <li key={item.id}
      className={canSelect ? 'stage-selectable-row' : undefined}>
      {canSelect && <input type="checkbox" aria-label={'Select ' + candidateName(item.candidate)}
        checked={selected.has(item.id)}
        disabled={busy || list.revision !== revision || item.status !== 'active' || (selected.size >= 100 && !selected.has(item.id))}
        onChange={() => toggleRows([item], selected.has(item.id))} />}
      <button type="button" disabled={busy} aria-current={id === item.id ? 'true' : undefined} onClick={event => {
        selectedRow.current = event.currentTarget; open(item.id);
      }}>
        <span className="stage-row-columns">
          <span><strong>{candidateName(item.candidate)}</strong>{item.candidate.current_position && <small>{item.candidate.current_position}</small>}</span>
          <span>{item.candidate.primary_email || '—'}</span>
          <span>{item.candidate.location || '—'}</span>
          <span>{openStage === completed ? item.status : item.source || '—'}</span>
        </span>
      </button>
    </li>)}</ul>}
    {list?.data?.total === 0 && <p>{query ? 'No matching applications.' : 'No applications in this step.'}</p>}
    {canSelect && selected.size > 0 && <div className="bulk-action-bar">
      <strong aria-live="polite">{selected.size} selected</strong>
      <button type="button" className="text-button" disabled={busy} onClick={() => setSelected(new Map())}>Clear</button>
      <button type="button" disabled={busy || stages.length < 2} onClick={() => { setBulkError(''); setBulkAction('move'); }}>
        Move to stage
      </button>
      {['reject', 'withdraw'].map(action => <button type="button" className="secondary" key={action}
        disabled={busy} onClick={() => { setBulkError(''); setBulkAction(action); }}>
        {action === 'reject' ? 'Reject' : 'Withdraw'}
      </button>)}
    </div>}
    {pages > 1 && <nav className="stage-actions" aria-label="Application pages">
      <button className="secondary" disabled={busy || page <= 1} onClick={() => change({ page: page - 1 })}>Previous</button>
      <span>{page} / {pages}</span>
      <button className="secondary" disabled={busy || page >= pages} onClick={() => change({ page: page + 1 })}>Next</button>
    </nav>}
  </div>;

  return <>
    <StageNavigation stages={stages} selected={openStage} disabled={busy} onSelect={stage => {
      if (stage !== openStage) selectStage(stage);
    }} />
    <div className={'stage-workspace' + (id ? ' stage-workspace-inspecting' : '')}>
    <section className="stage-groups" aria-label="Applications in selected step">
      {notice && <p className="success" role="status">{notice.text}{notice.destination && notice.destination !== openStage && <>
        {' '}<button className="text-button" type="button" onClick={() => selectStage(notice.destination)}>View destination</button>
      </>}</p>}
      {stageResult?.error && <p className="error" role="alert">{stageResult.error.message} <button className="text-button" onClick={refresh}>Retry</button></p>}
      {!stageResult && <p role="status">Loading hiring steps…</p>}
      {initial && openStage === initial.id && job.status === 'open' &&
        <Link className="button stage-add-person" to={'/jobs/' + encodeURIComponent(job.id) + '/candidates/add'}>Add candidates</Link>}
      {openStage && displayList}
    </section>
    {id && <div className="stage-inspection">
      <button className="text-button" type="button" autoFocus disabled={busy} onClick={() => {
        returningToList.current = true;
        change({ stage: openStage, application: null });
      }}>Back to applications</button>
      {!detailResult ? <p role="status">Loading application…</p>
        : !application ? <p className="error" role="alert">{detailResult.error?.message || 'This application belongs to a different job.'}</p>
        : <ApplicationInspector key={id} application={application}
            activity={<History id={id} revision={revision} />} error={!outcomeAction && problem}
            actions={<div className="stage-actions">
              {canProcess && application.status === 'active' && <>
                {next && <button type="button" disabled={busy || detailResult.revision !== revision} onClick={() => update('stage', {
                  stage_id: next.id, expected_stage_id: application.current_stage.id, next_only: true,
                })}>Move to {next.name}</button>}
                {application.current_stage.kind === 'offer' && <button type="button" disabled={busy} onClick={() => { setProblem(''); setOutcomeAction('hire'); }}>Hire</button>}
                <button className="secondary" type="button" disabled={busy} onClick={() => setCvEdit(application)}>{application.cv_document ? 'Change CV' : 'Add CV'}</button>
                <details className="workspace-menu"><summary aria-label="More application actions">⋯</summary><div>
                  {['reject', 'withdraw'].map(action => <button key={action} className="text-button" type="button" disabled={busy}
                    onClick={() => { setProblem(''); setOutcomeAction(action); }}>{action === 'reject' ? 'Reject' : 'Withdraw'}</button>)}
                </div></details>
              </>}
              {canProcess && application.status !== 'active' && <button className="secondary" type="button" disabled={busy}
                onClick={() => { setProblem(''); setOutcomeAction('reopen'); }}>Reopen</button>}
            </div>} /> }
    </div>}
    {bulkAction === 'move' && selected.size > 0 && <BulkStageDialog count={selected.size} job={job}
      stages={stages.filter(stage => stage.id !== openStage)}
      initialStage={stages[stages.findIndex(stage => stage.id === openStage) + 1]?.id}
      busy={busy} error={bulkError} onSubmit={stageId => updateSelected(stageId)} onClose={() => setBulkAction(null)} onReload={refresh} />}
    {['reject', 'withdraw'].includes(bulkAction) && selected.size > 0 &&
      <OutcomeDialog action={bulkAction} count={selected.size} busy={busy} error={bulkError}
        onClose={() => setBulkAction(null)}
        onSubmit={payload => updateSelected(null, bulkAction === 'reject' ? 'rejected' : 'withdrawn', payload.reason_id)} />}
    {application && outcomeAction && <OutcomeDialog action={outcomeAction} application={application} stages={stages} busy={busy} error={problem}
      onClose={() => { setOutcomeAction(null); setProblem(''); }} onSubmit={payload => update(outcomeAction, payload)} />}
    {cvEdit && <ChangeCvDialog application={cvEdit} onClose={() => setCvEdit(null)} onSaved={() => { setCvEdit(null); refresh(); }} />}
    </div>
  </>;
}
