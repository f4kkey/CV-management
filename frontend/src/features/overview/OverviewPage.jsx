import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApiRead } from '../../shared/api/useApiRead';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';

function RequestStatus({ result, onRetry, label }) {
  if (!result) return <p className="overview-message" role="status">Loading {label}…</p>;
  if (result.error) return <p className="overview-message error" role="alert">{result.error.message}{' '}
    <button className="text-button" onClick={onRetry}>Retry</button></p>;
  return null;
}

export default function OverviewPage() {
  const [revision, setRevision] = useState(0);
  const queue = useApiRead('/overview', revision);
  const latest = useApiRead('/applications?status=active&page_size=8&sort=stage_changed_at', revision);
  const retry = () => setRevision(value => value + 1);

  return <CandidateShell>
    <header className="page-header">
      <h1>Overview</h1>
      <div className="page-actions">
        <Link className="button secondary" to="/jobs/new">Create job</Link>
        <Link className="button" to="/extract"><Icon name="upload" />Import CV</Link>
      </div>
    </header>
    <div className="overview-work">
      <section className="workspace-section">
        <header className="section-heading"><h2>Needs attention</h2></header>
        <RequestStatus result={queue} onRetry={retry} label="recruiting queues" />
        {queue?.data?.intake.map(item => <div key={item.job_id} className="overview-task">
          <div><strong>{item.title}</strong><p>{item.count} in {item.stage_name}</p></div>
          <Link className="button compact" to={'/pipeline?' + new URLSearchParams({
            job: item.job_id, stage: item.stage_id,
          })} aria-label={'Review applications for ' + item.title}>Review applications</Link>
        </div>)}
        {!!queue?.data?.identity_reviews && <div className="overview-task">
          <div><strong>CV identity review</strong><p>{queue.data.identity_reviews} {queue.data.identity_reviews === 1 ? 'CV needs' : 'CVs need'} confirmation</p></div>
          <Link className="button compact" to="/cvs?status=needs_review">Resolve matches</Link>
        </div>}
        {queue?.data && !queue.data.intake.length && !queue.data.identity_reviews &&
          <p className="overview-message">No applications at the first step and no CV matches to confirm.</p>}
      </section>
      <section className="workspace-section">
        <header className="section-heading"><h2>Recently updated applications</h2></header>
        <RequestStatus result={latest} onRetry={retry} label="recent applications" />
        {!!latest?.data?.items.length && <div className="overview-table">
          <div className="overview-application overview-table-head"><span>Candidate</span><span>Job</span><span>Current stage</span><span>Stage updated</span></div>
          {latest.data.items.map(application => <div key={application.id} className="overview-application">
            <Link to={'/pipeline?' + new URLSearchParams({
              job: application.job.id, stage: application.current_stage.id, application: application.id,
            })}>{application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate'}</Link>
            <span>{application.job.title}</span><span>{application.current_stage.name}</span>
            <time dateTime={application.stage_changed_at}>{new Date(application.stage_changed_at).toLocaleString()}</time>
          </div>)}
        </div>}
        {latest?.data?.items.length === 0 && <p className="overview-message">No active applications.</p>}
      </section>
    </div>
  </CandidateShell>;
}
