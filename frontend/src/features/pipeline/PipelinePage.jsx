import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';
import JobApplications from './JobApplications';

export default function PipelinePage() {
  const [params, setParams] = useSearchParams();
  const selectedId = params.get('job');
  const [jobs, setJobs] = useState([]);
  const [job, setJob] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function allJobs() {
      const first = await api('/jobs?page_size=100&sort=updated_at');
      const items = [...first.items];
      for (let page = 2; (page - 1) * 100 < first.total; page += 1) {
        const next = await api('/jobs?page_size=100&sort=updated_at&page=' + page);
        items.push(...next.items);
      }
      return { items: [...new Map(items.map(item => [item.id, item])).values()] };
    }
    allJobs().then(result => {
      if (!active) return;
      const operational = result.items.filter(item => ['open', 'paused'].includes(item.status));
      setJobs(operational);
      if (!selectedId && operational[0]) setParams({ job: operational[0].id }, { replace: true });
      if (!operational.length) setLoading(false);
    }).catch(problem => { if (active) { setError(problem.message); setLoading(false); } });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    setLoading(true);
    api(`/jobs/${selectedId}`).then(value => { if (active) { setJob(value); setError(''); } })
      .catch(problem => { if (active) setError(problem.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [selectedId]);

  return <CandidateShell>
    <header className="page-header pipeline-page-header">
      <div><h1>Pipeline</h1><p>Review and move applications for one job at a time.</p></div>
      <div className="pipeline-job-picker">
        <label htmlFor="pipeline-job">Job</label>
        <select id="pipeline-job" value={selectedId || ''} onChange={event => setParams({ job: event.target.value })} disabled={!jobs.length}>
          {!jobs.length && <option value="">No open jobs</option>}
          {jobs.map(item => <option value={item.id} key={item.id}>{item.title} · {item.active_application_count} active</option>)}
        </select>
        {job && <Link className="icon-link" to={`/jobs/${job.id}`} title="Open job details" aria-label="Open job details"><Icon name="arrow" /></Link>}
      </div>
    </header>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="page-loading">Loading pipeline…</div> : job ? <>
      <section className="pipeline-context">
        <div><span className={`job-status ${job.status}`}>{job.status}</span><h2>{job.title}</h2><p>{[job.department, job.location, job.employment_type].filter(Boolean).join(' · ') || 'Job details not set'}</p></div>
        <dl><div><dt>Active</dt><dd>{job.active_application_count}</dd></div><div><dt>All applications</dt><dd>{job.application_count}</dd></div><div><dt>Hired</dt><dd>{job.hired_count}</dd></div></dl>
      </section>
      <JobApplications key={job.id} job={job} compactHeading />
    </> : <section className="workspace-section page-empty"><Icon name="pipeline" size={30} /><h2>No operational jobs</h2><p>Create and open a job before adding candidates to its pipeline.</p><Link className="button" to="/jobs">Go to jobs</Link></section>}
  </CandidateShell>;
}
