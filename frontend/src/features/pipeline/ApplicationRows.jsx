import React from 'react';
import { useDraggable } from '@dnd-kit/core';
import Icon from '../../shared/ui/Icon';
import { Link } from 'react-router-dom';
import ApplicationHistory from './ApplicationHistory';

function timeInStage(value) {
  const days = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86400000));
  if (!days) return 'Today';
  return `${days} day${days === 1 ? '' : 's'}`;
}

export function ApplicationCard({ application, stages, busy, history, onMove, onAction, onHistory, onInspect }) {
  const name = application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate';
  const disabled = busy || !['open', 'paused'].includes(application.job.status);
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging } = useDraggable({
    id: application.id, disabled, data: { application },
  });
  return <article ref={setNodeRef} className={'pipeline-card' + (isDragging ? ' pipeline-card-dragging' : '')}>
    <div className="pipeline-card-top">
      <button ref={setActivatorNodeRef} type="button" className="drag-handle" disabled={disabled}
        {...attributes} {...listeners} aria-label={'Drag ' + name + ' to another stage'}>
        <Icon name="grip" size={18} />
      </button>
      <button type="button" className="application-name pipeline-card-name" onClick={() => onInspect(application.id)}>
        <strong>{name}</strong>
        <small>{application.candidate.current_position || application.candidate.location}</small>
      </button>
    </div>
    <dl className="pipeline-card-meta">
      <div><dt>CV</dt><dd>{application.cv_document
        ? <Link to={`/candidates/${application.candidate.id}?tab=cvs&document=${application.cv_document.id}`}>{application.cv_document.filename}</Link>
        : 'No CV selected'}</dd></div>
      <div><dt>Source</dt><dd>{application.source || 'Not set'}</dd></div>
      <div><dt>Applied</dt><dd>{new Date(application.applied_at).toLocaleDateString()}</dd></div>
      <div><dt>In stage</dt><dd>{timeInStage(application.stage_changed_at)}</dd></div>
    </dl>
    <div className="pipeline-card-actions">
      <select
        aria-label={`Move ${name}`}
        disabled={disabled}
        value={application.current_stage.id}
        onChange={event => onMove(application, event.target.value)}
      >
        {stages.map(stage => <option key={stage.id} value={stage.id}>{stage.name}</option>)}
      </select>
      {application.current_stage.kind === 'offer' && <button type="button" disabled={disabled} onClick={() => onAction('hire', application)}>Hire</button>}
      <details className="pipeline-card-menu">
        <summary aria-label={`More actions for ${name}`}>More</summary>
        <div>
          <button type="button" disabled={disabled} onClick={() => onAction('reject', application)}>Reject</button>
          <button type="button" disabled={disabled} onClick={() => onAction('withdraw', application)}>Withdraw</button>
          <button type="button" disabled={busy || !['open', 'paused'].includes(application.job.status)} onClick={() => onAction('change-cv', application)}>{application.cv_document ? 'Change CV' : 'Add CV'}</button>
          <button type="button" onClick={() => onHistory(application.id)}>History</button>
        </div>
      </details>
    </div>
    {history && <ApplicationHistory items={history} />}
  </article>;
}

export function CompletedRow({ application, history, onAction, onHistory }) {
  const name = application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate';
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
