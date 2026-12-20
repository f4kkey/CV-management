import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';

function StageStrip({ stages }) {
  stages = stages || [];
  const total = stages.reduce((sum, stage) => sum + stage.count, 0);
  return <div className="stage-strip" aria-label={total ? `${total} active applications by stage` : 'No active applications'}>
    {stages.map((stage, index) => <span key={stage.id} style={{ '--stage-width': `${total ? Math.max(5, stage.count / total * 100) : 100 / Math.max(1, stages.length)}%`, '--stage-index': index }} title={`${stage.name}: ${stage.count}`} />)}
  </div>;
}

function formatRelative(value) {
  const days = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86400000));
  return days === 0 ? 'Today' : days === 1 ? 'Yesterday' : `${days} days ago`;
}

export default function OverviewPage() {
  const [data, setData] = useState({ jobs: [], candidates: 0, applications: [], extractions: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([
      api('/jobs?page_size=100&sort=updated_at'),
      api('/candidates?page_size=1'),
      api('/applications?status=active&page_size=8&sort=stage_changed_at'),
      api('/extractions'),
    ]).then(([jobs, candidates, applications, extractions]) => {
      if (active) setData({ jobs: jobs.items, candidates: candidates.total, applications: applications.items, extractions });
    }).catch(problem => { if (active) setError(problem.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const openJobs = useMemo(() => data.jobs.filter(job => job.status === 'open'), [data.jobs]);
  const activeApplications = data.jobs.reduce((sum, job) => sum + (job.active_application_count || 0), 0);
  const reviews = data.extractions.filter(item => item.candidate_match_status === 'needs_review').length;

  return <CandidateShell>
    <header className="page-header overview-header">
      <div><h1>Overview</h1><p>Hiring work that needs attention across active jobs.</p></div>
      <div className="page-actions"><Link className="button secondary" to="/jobs">Create job</Link><Link className="button" to="/extract"><Icon name="upload" />Import CV</Link></div>
    </header>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="overview-status" aria-label="Recruiting status">
      <div><strong>{openJobs.length}</strong><span>Open jobs</span><small>{data.jobs.filter(job => job.status === 'draft').length} drafts</small></div>
      <div><strong>{activeApplications}</strong><span>Active applications</span><small>Across all open roles</small></div>
      <div><strong>{data.candidates}</strong><span>Candidates</span><small>Searchable profiles</small></div>
      <div className={reviews ? 'needs-attention' : ''}><strong>{reviews}</strong><span>Identity reviews</span><small>{reviews ? 'Confirmation required' : 'No pending matches'}</small></div>
    </section>

    {loading ? <div className="page-loading">Loading recruiting workspace…</div> : <div className="overview-grid">
      <section className="workspace-section jobs-progress">
        <div className="section-heading"><div><h2>Jobs in progress</h2><p>Active candidates by hiring stage.</p></div><Link to="/jobs">View all jobs <Icon name="arrow" size={15} /></Link></div>
        <div className="overview-job-list">
          {openJobs.slice(0, 6).map(job => <Link to={`/pipeline?job=${job.id}`} key={job.id}>
            <div className="job-progress-title"><span><strong>{job.title}</strong><small>{[job.department, job.location].filter(Boolean).join(' · ') || 'Details not set'}</small></span><b>{job.active_application_count || 0}</b></div>
            <StageStrip stages={job.stage_counts} />
            <div className="stage-legend">{(job.stage_counts || []).filter(stage => stage.count).map(stage => <span key={stage.id}>{stage.name} <b>{stage.count}</b></span>)}{!job.active_application_count && <span>No active applications</span>}</div>
          </Link>)}
          {!openJobs.length && <div className="inline-empty"><h3>No open jobs</h3><p>Open a job with requirements to start its hiring pipeline.</p><Link className="button" to="/jobs">Go to jobs</Link></div>}
        </div>
      </section>

      <aside className="workspace-section activity-panel">
        <div className="section-heading"><div><h2>Recent movement</h2><p>Latest active applications.</p></div><Link to="/pipeline">Open pipeline <Icon name="arrow" size={15} /></Link></div>
        <div className="activity-list">
          {data.applications.map(application => <Link to={'/pipeline?' + new URLSearchParams({
            job: application.job.id, stage: application.current_stage.id, application: application.id,
          })} key={application.id}>
            <span className="avatar compact-avatar">{(application.candidate.full_name || '?')[0].toUpperCase()}</span>
            <span><strong>{application.candidate.full_name || 'Unnamed candidate'}</strong><small>{application.job.title}</small></span>
            <span className="activity-stage"><b>{application.current_stage.name}</b><small>{formatRelative(application.stage_changed_at)}</small></span>
          </Link>)}
          {!data.applications.length && <div className="inline-empty compact-empty"><h3>No active applications</h3><p>Add a candidate from an open job pipeline.</p></div>}
        </div>
      </aside>
    </div>}
  </CandidateShell>;
}
