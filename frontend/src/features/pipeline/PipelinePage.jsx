import React, { useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import CandidateShell from '../../app/layout/CandidateShell';
import JobApplications, { usePipelineData } from './JobApplications';

function JobSwitcher({ currentJob }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const filters = new URLSearchParams({ page: String(page), page_size: '12', sort: 'title', direction: 'asc' });
  if (query.trim()) filters.set('q', query.trim());
  const jobs = usePipelineData(open ? '/jobs?' + filters : null);
  const positions = jobs?.data?.items.filter(item => item.status !== 'draft') || [];
  return <details className="pipeline-job-picker" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Switch job</summary>
    <div className="pipeline-job-options">
      <label>Find job<input value={query} placeholder="Job title or department" onChange={event => {
        setQuery(event.target.value); setPage(1);
      }} /></label>
      {!jobs && <p role="status">Loading jobs…</p>}
      {jobs?.error && <p className="error" role="alert">{jobs.error.message}</p>}
      {jobs?.data && positions.length === 0 && <p>No hiring pipelines on this page.</p>}
      <ul>{positions.map(job => <li key={job.id}>{job.id === currentJob
        ? <strong aria-current="true">{job.title}</strong>
        : <Link to={'/pipeline?' + new URLSearchParams({ job: job.id })}
          onClick={event => { event.currentTarget.closest('details').open = false; }}>{job.title}</Link>}
      </li>)}</ul>
      {(page > 1 || jobs?.data?.total > page * 12) && <nav className="stage-actions" aria-label="Job pages">
        <button className="secondary compact" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
        <button className="secondary compact" disabled={!jobs?.data || page * 12 >= jobs.data.total}
          onClick={() => setPage(page + 1)}>Next</button>
      </nav>}
    </div>
  </details>;
}

export default function PipelinePage() {
  const [params] = useSearchParams();
  const id = params.get('job');
  const legacyIntake = params.get('add') === '1';
  const [revision, setRevision] = useState(0);
  const result = usePipelineData(id && !legacyIntake ? '/jobs/' + encodeURIComponent(id) : null, revision);
  const job = result?.data;
  const metadata = job && [job.department, job.location].filter(Boolean).join(' · ');
  if (!id) return <Navigate to="/jobs" replace />;
  if (legacyIntake) {
    const importParams = new URLSearchParams();
    for (const key of ['candidate', 'cv']) {
      if (params.get(key)) importParams.set(key, params.get(key));
    }
    return <Navigate to={'/jobs/' + encodeURIComponent(id) + '/candidates/add' + (importParams.size ? '?' + importParams : '')} replace />;
  }
  return <CandidateShell>
    <Link className="back-link" to="/jobs">‹ Jobs</Link>
    <header className="page-header">
      <div>
        <div className="job-title-line"><h1>{job?.title || 'Hiring pipeline'}</h1>
          {job && <span className={'job-status ' + job.status}>{job.status}</span>}
        </div>
        {metadata && <p>{metadata}</p>}
      </div>
      <div className="pipeline-header-actions">
        {job && <Link className="button secondary" to={'/jobs/' + job.id}>Job info</Link>}
        <JobSwitcher currentJob={id} />
      </div>
    </header>
    {!result && <p role="status">Loading pipeline…</p>}
    {result?.error && <p role="alert" className="error">{result.error.message}</p>}
    {job && <JobApplications key={job.id} job={job} onChanged={() => setRevision(value => value + 1)} />}
  </CandidateShell>;
}
