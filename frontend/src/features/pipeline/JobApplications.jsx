import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import AddApplicationForm, { candidateName } from './AddApplicationForm';
import ApplicationInspector from './ApplicationInspector';
import ChangeCvDialog from './ChangeCvDialog';
import ApplicationHistory from './ApplicationHistory';

const outcomes = ['hired', 'rejected', 'withdrawn'];
const completed = 'completed';

export function usePipelineData(path, revision = 0) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ path, revision, data }); })
      .catch(error => { if (!controller.signal.aborted) setResult({ path, revision, error }); });
    return () => controller.abort();
  }, [path, revision]);
  return path && result?.path === path ? result : null;
}

export function StageNavigation({ stages, selected, onSelect }) {
  const active = useRef(null);
  useEffect(() => {
    active.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [selected]);

  return <nav className="stage-navigation" aria-label="Hiring steps">
    {[...stages, { id: completed, name: 'Completed' }].map(stage =>
      <button key={stage.id} type="button" aria-pressed={selected === stage.id}
        ref={selected === stage.id ? active : undefined} onClick={() => onSelect(stage.id)}>
        {stage.name}{stage.application_count != null && <span className="stage-count">{stage.application_count}</span>}
      </button>)}
  </nav>;
}

function History({ id, revision }) {
  const result = usePipelineData('/applications/' + id + '/history', revision);
  if (result?.error) return <p role="alert" className="error">{result.error.message}</p>;
  return result?.data ? <ApplicationHistory items={result.data} /> : <p role="status">Loading activity…</p>;
}

function OutcomeDialog({ action, application, stages, onClose, onSubmit, busy, error }) {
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
        <h2 id="pipeline-outcome-title">{action[0].toUpperCase() + action.slice(1)} {candidateName(application.candidate)}?</h2>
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
        <label>Note{action === 'reopen' ? ' (required)' : ' (optional)'}
          <textarea name="note" maxLength={2000} required={action === 'reopen'} /></label>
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
  const [notice, setNotice] = useState(null);
  const [problem, setProblem] = useState('');
  const [outcomeAction, setOutcomeAction] = useState(null);
  const [cvEdit, setCvEdit] = useState(null);
  const [activity, setActivity] = useState(false);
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
  const add = params.get('add') === '1' && job.status === 'open';
  const openStage = add ? initial?.id
      : application ? (application.status === 'active' ? application.current_stage.id : completed)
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
    const updated = new URLSearchParams(params);
    updated.delete('layout');
    for (const [key, value] of Object.entries(values)) {
      if (value == null || value === '') updated.delete(key);
      else updated.set(key, value);
    }
    setParams(updated, { replace: true });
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
    setProblem(''); setActivity(false);
    change({ application: id, add: null, candidate: null, cv: null });
  }

  function selectStage(stage) {
    setNotice(null); setProblem(''); setActivity(false);
    change({ stage, page: null, status: null, q: null, application: null, add: null, candidate: null, cv: null });
  }

  function refresh() {
    setRevision(value => value + 1);
    onChanged?.();
  }

  async function onAdd(payload) {
    setBusy(true);
    try {
      const saved = await api('/jobs/' + job.id + '/applications', jsonOptions('POST', payload));
      change({ stage: saved.current_stage.id, application: saved.id, add: null, candidate: null, cv: null, page: null, q: null, status: null });
      setNotice({ text: 'Candidate added to ' + saved.current_stage.name + '.' });
      refresh();
    } finally { setBusy(false); }
  }

  async function update(action, payload) {
    setBusy(true); setProblem('');
    try {
      const item = await api('/applications/' + application.id + '/' + action, jsonOptions('POST', payload));
      setOutcomeAction(null);
      const destination = item.status === 'active' ? item.current_stage.id : completed;
      setNotice({ text: item.status === 'active' ? 'Moved to ' + item.current_stage.name + '.' : 'Application marked ' + item.status + '.', destination });
      change({ application: null, stage: openStage });
      refresh();
    } catch (error) {
      setProblem(error.message);
      if (error.status === 409) refresh();
    } finally { setBusy(false); }
  }

  const displayList = <div className="stage-list">
    {openStage === completed && <label>Outcome<select value={outcome} onChange={event => change({ stage: completed, status: event.target.value, application: null, page: null })}>
      <option value={completed}>All completed</option>
      {outcomes.map(value => <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>)}
    </select></label>}
    <label>Search this step<input value={query} onChange={event => change({ q: event.target.value, page: null })} placeholder="Name or email" /></label>
    {(!list || list.revision !== revision) && <p role="status">Loading applications…</p>}
    {list?.error && <p className="error" role="alert">{list.error.message} <button className="text-button" onClick={refresh}>Retry</button></p>}
    {list?.data && <ul className="stage-people">{list.data.items.map(item => <li key={item.id}>
      <button type="button" aria-current={id === item.id ? 'true' : undefined} onClick={event => {
        selectedRow.current = event.currentTarget; open(item.id);
      }}>
        <strong>{candidateName(item.candidate)}</strong>
        <small>{openStage === completed ? item.status : item.candidate.current_position || (item.candidate.full_name && item.candidate.primary_email)}</small>
      </button>
    </li>)}</ul>}
    {list?.data?.total === 0 && <p>{query ? 'No matching applications.' : 'No applications in this step.'}</p>}
    {pages > 1 && <nav className="stage-actions" aria-label="Application pages">
      <button className="secondary" disabled={page <= 1} onClick={() => change({ page: page - 1 })}>Previous</button>
      <span>{page} / {pages}</span>
      <button className="secondary" disabled={page >= pages} onClick={() => change({ page: page + 1 })}>Next</button>
    </nav>}
  </div>;

  return <>
    <StageNavigation stages={stages} selected={openStage} onSelect={stage => {
      if (stage !== openStage) selectStage(stage);
    }} />
    <div className={'stage-workspace' + (id ? ' stage-workspace-inspecting' : '')}>
    <section className="stage-groups" aria-label="Applications in selected step">
      {notice && <p className="success" role="status">{notice.text}{notice.destination && notice.destination !== openStage && <>
        {' '}<button className="text-button" type="button" onClick={() => selectStage(notice.destination)}>View destination</button>
      </>}</p>}
      {stageResult?.error && <p className="error" role="alert">{stageResult.error.message} <button className="text-button" onClick={refresh}>Retry</button></p>}
      {!stageResult && <p role="status">Loading hiring steps…</p>}
      {initial && openStage === initial.id && job.status === 'open' && (add
          ? <AddApplicationForm key={params.get('candidate') || 'search'} jobId={job.id} candidateId={params.get('candidate')}
              cvId={params.get('cv')} busy={busy} onAdd={onAdd} onOpenExisting={open}
              onClose={() => change({ add: null, candidate: null, cv: null })} />
          : <button type="button" className="stage-add-person" onClick={() => {
              setNotice(null);
              change({ stage: initial.id, add: '1', application: null });
            }}>Add candidate</button>)}
      {openStage && displayList}
    </section>
    {id && <div className="stage-inspection">
      <button className="text-button" type="button" autoFocus onClick={() => {
        returningToList.current = true;
        change({ stage: openStage, application: null });
      }}>Back to applications</button>
      {!detailResult ? <p role="status">Loading application…</p>
        : !application ? <p className="error" role="alert">{detailResult.error?.message || 'This application belongs to a different job.'}</p>
        : <>
          <ApplicationInspector key={id} application={application}>
            <div className="stage-actions">
              {canProcess && application.status === 'active' && <>
                {next && <button type="button" disabled={busy} onClick={() => update('stage', {
                  stage_id: next.id, expected_stage_id: application.current_stage.id, next_only: true,
                })}>Move to {next.name}</button>}
                {application.current_stage.kind === 'offer' && <button type="button" disabled={busy} onClick={() => { setProblem(''); setOutcomeAction('hire'); }}>Hire</button>}
                <button className="secondary" type="button" disabled={busy} onClick={() => setCvEdit(application)}>{application.cv_document ? 'Change CV' : 'Add CV'}</button>
                <details className="stage-more"><summary>More actions</summary>
                  {['reject', 'withdraw'].map(action => <button key={action} className="text-button" type="button" disabled={busy}
                    onClick={() => { setProblem(''); setOutcomeAction(action); }}>{action === 'reject' ? 'Reject' : 'Withdraw'}</button>)}
                </details>
              </>}
              {canProcess && application.status !== 'active' && <button className="secondary" type="button" disabled={busy}
                onClick={() => { setProblem(''); setOutcomeAction('reopen'); }}>Reopen</button>}
            </div>
            {problem && !outcomeAction && <p role="alert" className="error">{problem}</p>}
          </ApplicationInspector>
          <section className="stage-activity">
            <button className="secondary" type="button" aria-expanded={activity} onClick={() => setActivity(value => !value)}>Activity</button>
            {activity && <History id={id} revision={revision} />}
          </section>
        </>}
    </div>}
    {application && outcomeAction && <OutcomeDialog action={outcomeAction} application={application} stages={stages} busy={busy} error={problem}
      onClose={() => { setOutcomeAction(null); setProblem(''); }} onSubmit={payload => update(outcomeAction, payload)} />}
    {cvEdit && <ChangeCvDialog application={cvEdit} onClose={() => setCvEdit(null)} onSaved={() => { setCvEdit(null); refresh(); }} />}
    </div>
  </>;
}
