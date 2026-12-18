import React, { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import CandidateShell from '../../app/layout/CandidateShell';
import { api } from '../../shared/api/api';

export default function HiringReview() {
  const { jobId } = useParams();
  const [params] = useSearchParams();
  const page = Math.max(1, Number.parseInt(params.get('page'), 10) || 1);
  const path = jobId ? `/review/jobs/${jobId}/pipeline?page=${page}` : '/review/jobs';
  const [result, setResult] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(data => setResult({ path, data })).catch(problem => {
      if (problem.name !== 'AbortError') {
        setResult({ path, error: problem.status === 404 ? 'This job is no longer available to you.' : problem.message });
      }
    });
    return () => controller.abort();
  }, [path]);

  const current = result?.path === path ? result : null;
  const data = current?.data;
  const detail = jobId && data;
  const stageNames = new Map(detail ? data.stages.map(stage => [stage.id, stage.name]) : []);
  return <CandidateShell>
    {jobId && <Link className="back-link" to="/review">Assigned jobs</Link>}
    <header className="page-header"><div><h1>{detail ? data.job.title : jobId ? 'Job pipeline' : 'Assigned jobs'}</h1>
      {detail && <p>{[data.job.department, data.job.location, data.job.status].filter(Boolean).join(' · ')}</p>}
    </div></header>
    {!current && <p role="status" className="loading-line">Loading {jobId ? 'pipeline' : 'jobs'}…</p>}
    {current?.error && <p className="error" role="alert">{current.error}</p>}
    {detail && <>
      <div className="review-stages" aria-label="Hiring stages">
        {data.stages.filter(stage => stage.active).map(stage => <span key={stage.id}>{stage.name}</span>)}
      </div>
      <section className="detail-card permissions-table" aria-label="Applications">
        {data.applications.length ? <table>
          <thead><tr><th scope="col">Candidate</th><th scope="col">Stage</th><th scope="col">Status</th><th scope="col">Selected CV</th></tr></thead>
          <tbody>{data.applications.map(item => <tr key={item.id}>
            <th scope="row">{item.candidate_name || 'Unnamed candidate'}</th>
            <td>{stageNames.get(item.stage_id) || '—'}</td><td className="review-status">{item.status}</td>
            <td>{item.cv_url ? <a href={item.cv_url} target="_blank" rel="noreferrer">{item.cv_name}</a> : 'No CV selected'}</td>
          </tr>)}</tbody>
        </table> : <p>{data.total ? 'There are no applications on this page.' : 'No applications yet.'}</p>}
      </section>
      {(page > 1 || data.total > data.page_size) && <nav className="review-pages" aria-label="Application pages">
        {page > 1 && <Link className="button secondary" to={`?page=${page - 1}`}>Previous</Link>}
        <span>Page {page}</span>
        {page * data.page_size < data.total && <Link className="button secondary" to={`?page=${page + 1}`}>Next</Link>}
      </nav>}
    </>}
    {!jobId && data && <section className="detail-card permissions-table" aria-label="Assigned jobs">
      {data.length ? <table>
        <thead><tr><th scope="col">Job</th><th scope="col">Department</th><th scope="col">Location</th><th scope="col">Status</th></tr></thead>
        <tbody>{data.map(job => <tr key={job.id}>
          <th scope="row"><Link to={`/review/${job.id}`}>{job.title}</Link></th>
          <td>{job.department || '—'}</td><td>{job.location || '—'}</td><td className="review-status">{job.status}</td>
        </tr>)}</tbody>
      </table> : <p>Your administrator has not assigned any jobs to you yet.</p>}
    </section>}
  </CandidateShell>;
}
