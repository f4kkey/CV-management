import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, jsonOptions } from './api';
import CandidateShell from './CandidateShell';

const statuses = ['', 'draft', 'open', 'paused', 'closed', 'archived'];

export default function JobListPage() {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [department, setDepartment] = useState('');
  const [location, setLocation] = useState('');
  const [sort, setSort] = useState('updated_at');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0 });
  const [title, setTitle] = useState('');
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
      api(`/jobs?${params}`, { signal: controller.signal })
        .then(setData)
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

  function clearFilters() {
    setQuery(''); setStatus(''); setDepartment(''); setLocation(''); setSort('updated_at'); setPage(1);
  }

  return <CandidateShell>
    <div className="page-heading"><div><span className="eyebrow">JOB MANAGEMENT</span><h1>Jobs</h1><p>Create vacancies and define the evidence required from candidates.</p></div></div>
    <form className="job-create" onSubmit={createJob}>
      <input aria-label="New job title" value={title} onChange={event => setTitle(event.target.value)} placeholder="New job title" />
      <button disabled={!title.trim()}>Create draft job</button>
    </form>
    <section className="candidate-toolbar job-toolbar">
      <input aria-label="Search jobs" placeholder="Search title, department or description..." value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} />
      <select aria-label="Filter by status" value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}>{statuses.map(value => <option key={value} value={value}>{value || 'Active statuses'}</option>)}</select>
      <input aria-label="Filter by department" placeholder="Department" value={department} onChange={event => { setDepartment(event.target.value); setPage(1); }} />
      <input aria-label="Filter by job location" placeholder="Location" value={location} onChange={event => { setLocation(event.target.value); setPage(1); }} />
      <select aria-label="Sort jobs" value={sort} onChange={event => setSort(event.target.value)}><option value="updated_at">Recently updated</option><option value="created_at">Recently created</option><option value="title">Title</option><option value="status">Status</option></select>
      <button className="text-button" type="button" onClick={clearFilters}>Clear</button>
      <span>{data.total} job{data.total === 1 ? '' : 's'}</span>
    </section>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="job-table">
      <div className="job-head"><span>Job</span><span>Status</span><span>Location</span><span>Requirements</span><span>Updated</span></div>
      {data.items.map(job => <Link className="job-row" to={`/jobs/${job.id}`} key={job.id}>
        <span><strong>{job.title}</strong><small>{job.department || 'No department'}</small></span>
        <span className={`job-status ${job.status}`}>{job.status}</span>
        <span>{job.location || '-'}</span>
        <span>{job.requirement_count}</span>
        <span>{new Date(job.updated_at).toLocaleDateString()}</span>
      </Link>)}
      {!loading && !data.items.length && <div className="library-empty"><h2>No jobs found</h2><p>Create a draft job or change the filters.</p></div>}
      {loading && <div className="loading-line">Loading jobs…</div>}
    </section>
    <div className="pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * 25 >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div>
  </CandidateShell>;
}
