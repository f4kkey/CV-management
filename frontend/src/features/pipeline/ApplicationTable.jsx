import React, { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import ApplicationHistory from './ApplicationHistory';

export default function ApplicationTable({
  applications, stages, selected, busy, canProcess, history,
  onSelectionChange, onInspect, onMove, onAction, onHistory,
}) {
  const all = useRef(null);
  const eligible = applications.filter(item => item.status === 'active' && canProcess);
  const checked = eligible.filter(item => Object.hasOwn(selected, item.id)).length;
  useEffect(() => {
    if (all.current) all.current.indeterminate = checked > 0 && checked < eligible.length;
  }, [checked, eligible.length]);
  return <div className="application-table-scroll">
    <table className="application-table">
      <thead><tr>
        <th><input type="checkbox" ref={all} aria-label="Select all active applications on this page"
          checked={eligible.length > 0 && checked === eligible.length} disabled={busy || !eligible.length}
          onChange={event => onSelectionChange(event.target.checked
            ? Object.fromEntries(eligible.map(item => [item.id, item.current_stage.id])) : {})} /></th>
        <th>Candidate</th><th>CV</th><th>Stage</th><th>Status</th><th>In stage since</th><th>Actions</th>
      </tr></thead>
      <tbody>{applications.map(application => {
        const name = application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate';
        return <React.Fragment key={application.id}>
          <tr>
            <td><input type="checkbox" aria-label={'Select ' + name}
              checked={Object.hasOwn(selected, application.id)}
              disabled={busy || !canProcess || application.status !== 'active'}
              onChange={event => {
                const next = { ...selected };
                if (event.target.checked) next[application.id] = application.current_stage.id;
                else delete next[application.id];
                onSelectionChange(next);
              }} /></td>
            <td><button type="button" className="application-name" onClick={() => onInspect(application.id)}>{name}</button>
              <small>{application.candidate.current_position || application.candidate.location || 'Position not provided'}</small></td>
            <td>{application.cv_document
              ? <Link to={'/candidates/' + application.candidate.id + '?tab=cvs&document=' + application.cv_document.id}>{application.cv_document.filename}</Link>
              : <span className="missing">No CV selected</span>}</td>
            <td>{application.status === 'active'
              ? <select aria-label={'Move ' + name} disabled={busy || !canProcess} value={application.current_stage.id}
                  onChange={event => onMove(application, event.target.value)}>
                  {stages.map(stage => <option value={stage.id} key={stage.id}>{stage.name}</option>)}
                </select>
              : application.current_stage.name}</td>
            <td><span className={'application-outcome ' + application.status}>{application.status}</span>
              {application.disposition_reason && <small>{application.disposition_reason.name}</small>}</td>
            <td><time dateTime={application.stage_changed_at}>{new Date(application.stage_changed_at).toLocaleDateString()}</time></td>
            <td>{application.status !== 'active' ? <div className="completed-actions">
              <button type="button" className="text-button" disabled={busy} onClick={() => onHistory(application.id)}>History</button>
              <button type="button" className="secondary compact" disabled={busy || !canProcess} onClick={() => onAction('reopen', application)}>Reopen</button>
            </div> : <details className="pipeline-card-menu">
              <summary aria-label={'More actions for ' + name}>More</summary>
              <div>
                <button type="button" disabled={busy} onClick={() => onHistory(application.id)}>History</button>
                {application.status === 'active' ? <>
                  {application.current_stage.kind === 'offer' && <button type="button" disabled={busy || !canProcess} onClick={() => onAction('hire', application)}>Hire</button>}
                  <button type="button" disabled={busy || !canProcess} onClick={() => onAction('reject', application)}>Reject</button>
                  <button type="button" disabled={busy || !canProcess} onClick={() => onAction('withdraw', application)}>Withdraw</button>
                  <button type="button" disabled={busy || !canProcess} onClick={() => onAction('change-cv', application)}>{application.cv_document ? 'Change CV' : 'Add CV'}</button>
                </> : <button type="button" disabled={busy || !canProcess} onClick={() => onAction('reopen', application)}>Reopen</button>}
              </div>
            </details>}</td>
          </tr>
          {history[application.id] && <tr><td colSpan={7}><ApplicationHistory items={history[application.id]} /></td></tr>}
        </React.Fragment>;
      })}</tbody>
    </table>
    {!applications.length && <p className="pipeline-empty">No applications match these filters.</p>}
  </div>;
}
