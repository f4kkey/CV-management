import React, { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import OriginalCv from '../cv/preview/OriginalCv';
import CandidateShell from '../../app/layout/CandidateShell';
import { StageNavigation, usePipelineData } from '../pipeline/JobApplications';

export default function HiringReview() {
  const { jobId } = useParams();
  const [params, setParams] = useSearchParams();
  const [selected, setSelected] = useState(null);
  const page = Math.max(1, Number.parseInt(params.get('page'), 10) || 1);
  const base = '/review/jobs/' + jobId + '/pipeline';
  const summary = usePipelineData(jobId ? base + '?page=1' : '/review/jobs');
  const stages = summary?.data?.stages?.filter(stage => stage.active) || [];
  const requested = params.get('stage');
  const stage = requested === 'completed' || stages.some(item => item.id === requested)
    ? requested : stages[0]?.id || 'completed';
  const filters = new URLSearchParams({ page: String(page), status: stage === 'completed' ? 'completed' : 'active' });
  if (stage !== 'completed') filters.set('stage_id', stage);
  const list = usePipelineData(jobId && summary?.data ? base + '?' + filters : null);
  const job = summary?.data?.job;
  const person = list?.data?.applications.find(item => item.id === selected);
  const metadata = job && [job.department, job.location].filter(Boolean).join(' · ');

  function open(step, nextPage = 1) {
    setSelected(null);
    setParams({ stage: step, page: nextPage });
  }

  const applications = <div className="stage-list">
    {list?.error && <p className="error" role="alert">{list.error.message}</p>}
    {!list && <p role="status">Loading applications…</p>}
    {list?.data?.applications.length === 0 && <p>No applications in this step.</p>}
    <ul className="stage-people">{list?.data?.applications.map(item => <li key={item.id}>
      <button type="button" aria-current={item.id === selected ? 'true' : undefined} onClick={() => setSelected(item.id)}>
        {item.candidate_name || 'Unnamed candidate'}
      </button>
    </li>)}</ul>
    {list?.data && (page > 1 || page * list.data.page_size < list.data.total) &&
      <nav className="stage-actions" aria-label="Application pages">
        <button className="secondary" disabled={page === 1} onClick={() => open(stage, page - 1)}>Previous</button>
        <span>Page {page}</span>
        <button className="secondary" disabled={page * list.data.page_size >= list.data.total}
          onClick={() => open(stage, page + 1)}>Next</button>
      </nav>}
  </div>;

  return <CandidateShell>
    {jobId && <Link className="back-link" to="/review">‹ Assigned jobs</Link>}
    <header className="page-header"><div><h1>{job?.title || (jobId ? 'Job pipeline' : 'Assigned jobs')}</h1>
      {metadata && <p>{metadata}</p>}</div></header>
    {!summary && <p className="loading-line" role="status">Loading {jobId ? 'pipeline' : 'jobs'}…</p>}
    {summary?.error && <p className="error" role="alert">{summary.error.status === 404 ? 'This job is no longer available to you.' : summary.error.message}</p>}
    {job && <>
      <StageNavigation stages={stages} selected={stage} onSelect={step => { if (step !== stage) open(step); }} />
      <div className={'stage-workspace' + (person ? ' stage-workspace-inspecting' : '')}>
      <section className="stage-groups" aria-label="Applications in selected step">{applications}</section>
      {person && <div className="stage-inspection">
        <button type="button" className="text-button" onClick={() => setSelected(null)}>Back to applications</button>
        <section className="application-inspector" aria-label="Application details">
          <h3>{person.candidate_name || 'Unnamed candidate'}</h3>
          <p>{stages.find(item => item.id === person.stage_id)?.name} · {person.status}</p>
          {person.cv_url ? <OriginalCv filename={person.cv_name} source={person.cv_url} /> : <p>No CV selected.</p>}
        </section>
      </div>}
      </div>
    </>}
    {!jobId && summary?.data && <ul className="stage-people" aria-label="Assigned jobs">
      {summary.data.map(job => <li key={job.id}><Link className="button secondary" to={'/review/' + job.id}>{job.title}</Link></li>)}
    </ul>}
    {!jobId && summary?.data?.length === 0 && <p>No jobs assigned yet.</p>}
  </CandidateShell>;
}
