import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';

const statuses = ['', 'draft', 'open', 'paused', 'closed', 'archived'];

function JobProgress({ job }) {
  const stages = job.stage_counts || [];
  const activeCount = job.active_application_count || 0;
  return <div className="job-progress">
    <div className="job-progress-track">{stages.map((stage, index) => <span key={stage.id} className={stage.count ? 'has-applications' : ''} style={{ '--stage-index': index, '--stage-share': `${activeCount ? Math.max(4, stage.count / activeCount * 100) : 100 / Math.max(1, stages.length)}%` }} title={`${stage.name}: ${stage.count}`} />)}</div>
    <div>{stages.map(stage => <span key={stage.id}><b>{stage.count}</b>{stage.name}</span>)}{!stages.length && <span>Pipeline stages load with job details</span>}</div>
  </div>;
}

function JobRow({ job }) {
  return <article className="job-row">
    <Link className="job-row-primary" to={`/jobs/${job.id}`}>
      <span><strong>{job.title}</strong><small>{[job.department, job.location].filter(Boolean).join(' · ') || 'Department and location not set'}</small></span>
      <span className={`job-status ${job.status}`}>{job.status}</span>
    </Link>
    <JobProgress job={job} />
    <div className="job-row-meta"><span><strong>{job.active_application_count || 0}</strong><small>Active</small></span><span><strong>{job.application_count || 0}</strong><small>Total</small></span><span><strong>{job.requirement_count}</strong><small>Requirements</small></span><span><strong>{job.hired_count || 0}</strong><small>Hired</small></span></div>
    <div className="job-row-actions"><Link className="button secondary compact" to={`/jobs/${job.id}`}>Details</Link><Link className="button compact" to={`/pipeline?job=${job.id}`}>Pipeline <Icon name="arrow" size={15} /></Link></div>
  </article>;
}

export default function JobListPage() {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [department, setDepartment] = useState('');
  const [location, setLocation] = useState('');
  const [sort, setSort] = useState('updated_at');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0 });
  const [title, setTitle] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ page: String(page), page_size: '25', sort });
      if (query.trim()) params.set('q', query.trim());
      if (status) params.set('status', status);
      if (department.trim()) params.set('department', department.trim());
      if (location.trim()) params.set('location', location.trim());
      setLoading(true);
      api(`/jobs?${params}`, { signal: controller.signal }).then(value => { setData(value); setError(''); })
        .catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); })
        .finally(() => setLoading(false));
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, status, department, location, sort, page]);

  async function createJob(event) {
    event.preventDefault();
    if (!title.trim()) return;
    try {
      const job = await api('/jobs', jsonOptions('POST', { title }));
      navigate(`/jobs/${job.id}`);
    } catch (problem) { setError(problem.message); }
  }

  function clearFilters() { setQuery(''); setStatus(''); setDepartment(''); setLocation(''); setSort('updated_at'); setPage(1); }
  const filtered = Boolean(query || status || department || location || sort !== 'updated_at');

  return <CandidateShell>
    <header className="page-header">
      <div><h1>Jobs</h1><p>Open roles, hiring progress, requirements, and job-specific pipelines.</p></div>
      <button onClick={() => setShowCreate(value => !value)}><Icon name="plus" />{showCreate ? 'Cancel' : 'Create job'}</button>
    </header>
    {showCreate && <form className="create-strip" onSubmit={createJob}><div><strong>Create a draft job</strong><span>Add details and requirements before opening it.</span></div><input autoFocus aria-label="New job title" value={title} onChange={event => setTitle(event.target.value)} placeholder="Job title" /><button disabled={!title.trim()}>Create draft</button></form>}
    <section className="filter-bar job-filters" aria-label="Job filters">
      <label className="search-control"><Icon name="search" /><span className="sr-only">Search jobs</span><input placeholder="Search title, department or description" value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} /></label>
      <label><span>Status</span><select value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}>{statuses.map(value => <option key={value} value={value}>{value ? value[0].toUpperCase() + value.slice(1) : 'Active statuses'}</option>)}</select></label>
      <label><span>Department</span><input placeholder="Any department" value={department} onChange={event => { setDepartment(event.target.value); setPage(1); }} /></label>
      <label><span>Location</span><input placeholder="Any location" value={location} onChange={event => { setLocation(event.target.value); setPage(1); }} /></label>
      <label><span>Sort</span><select value={sort} onChange={event => setSort(event.target.value)}><option value="updated_at">Recently updated</option><option value="created_at">Recently created</option><option value="title">Title</option><option value="status">Status</option></select></label>
      {filtered && <button className="filter-clear" type="button" onClick={clearFilters}>Clear</button>}
    </section>
    <div className="list-summary"><strong>{data.total}</strong> job{data.total === 1 ? '' : 's'}{filtered && <span> matching the current filters</span>}</div>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="job-list">
      {data.items.map(job => <JobRow job={job} key={job.id} />)}
      {!loading && !data.items.length && <div className="page-empty"><Icon name="jobs" size={30} /><h2>{filtered ? 'No matching jobs' : 'No jobs yet'}</h2><p>{filtered ? 'Change or clear the filters to broaden the list.' : 'Create a draft job, define requirements, and open its pipeline.'}</p>{filtered && <button className="secondary" onClick={clearFilters}>Clear filters</button>}</div>}
      {loading && <div className="loading-row">Loading jobs…</div>}
    </section>
    <div className="pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * 25 >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div>
  </CandidateShell>;
}
