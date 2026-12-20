import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import CandidateShell from '../../app/layout/CandidateShell';
import JobApplications, { usePipelineData } from './JobApplications';

export default function PipelinePage() {
  const [params] = useSearchParams();
  const id = params.get('job');
  const [revision, setRevision] = useState(0);
  const result = usePipelineData(id ? '/jobs/' + encodeURIComponent(id) : null, revision);
  const job = result?.data;
  const metadata = job && [job.department, job.location].filter(Boolean).join(' · ');
  return <CandidateShell>
    <Link className="back-link" to="/jobs">‹ Jobs</Link>
    <header className="page-header">
      <div><h1>{job?.title || 'Hiring pipeline'}</h1>{metadata && <p>{metadata}</p>}</div>
      {job && <div className="page-actions"><span className={'job-status ' + job.status}>{job.status}</span>
        <Link className="button secondary" to={'/jobs/' + job.id + '?tab=process'}>Hiring stages</Link>
      </div>}
    </header>
    {!id && <p>Choose a position from Jobs to open its pipeline.</p>}
    {id && !result && <p role="status">Loading pipeline…</p>}
    {result?.error && <p role="alert" className="error">{result.error.message}</p>}
    {job && <JobApplications key={job.id} job={job} onChanged={() => setRevision(value => value + 1)} />}
  </CandidateShell>;
}
