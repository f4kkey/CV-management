import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';
import JobForm, { employmentLabel } from './JobForm';

const statuses = ['', 'draft', 'open', 'paused', 'closed', 'archived'];

function JobRow({ job }) {
  const location = [job.department, job.location, employmentLabel(job.employment_type)].filter(Boolean).join(' · ');
  return <article className="job-row job-pipeline-row">
    <Link className="job-row-primary" to={`/jobs/${job.id}`}>
      <span><strong>{job.title}</strong>{location && <small>{location}</small>}</span>
    </Link>
    <span className={`job-status ${job.status}`}>{job.status}</span>
    {job.status !== 'draft' && <Link className="button secondary compact" to={`/pipeline?job=${job.id}`}>Open pipeline <Icon name="arrow" size={15} /></Link>}
    {['open', 'paused'].includes(job.status) && !!job.stage_counts?.length &&
      <nav className="job-step-links" aria-label={'Hiring steps for ' + job.title}>
        {job.stage_counts.map(stage => <Link key={stage.id} to={'/pipeline?' + new URLSearchParams({ job: job.id, stage: stage.id })}>
          {stage.name} <span>{stage.count}</span>
        </Link>)}
      </nav>}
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
  const [saving, setSaving] = useState(false);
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
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, status, department, location, sort, page]);

  async function createJob(payload) {
    setSaving(true);
    setError('');
    try {
      const job = await api('/jobs', jsonOptions('POST', payload));
      navigate(`/jobs/${job.id}`);
    } catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  function clearFilters() { setQuery(''); setStatus(''); setDepartment(''); setLocation(''); setSort('updated_at'); setPage(1); }
  const filtered = Boolean(query || status || department || location || sort !== 'updated_at');

  return <CandidateShell>
    <header className="page-header">
      <h1>Jobs</h1>

      {!showCreate && <button onClick={() => setShowCreate(true)}><Icon name="plus" />Create job</button>}
    </header>
    {showCreate && <JobForm onSave={createJob} onCancel={() => setShowCreate(false)} saving={saving} />}
    <section className="filter-bar job-filters" aria-label="Job filters">
      <label className="search-control"><Icon name="search" /><span className="sr-only">Search jobs</span><input placeholder="Search title, department or description" value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} /></label>
      <label><span>Status</span><select value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}>{statuses.map(value => <option key={value} value={value}>{value ? value[0].toUpperCase() + value.slice(1) : 'Active statuses'}</option>)}</select></label>
      <label><span>Department</span><input placeholder="Any department" value={department} onChange={event => { setDepartment(event.target.value); setPage(1); }} /></label>
      <label><span>Location</span><input placeholder="Any location" value={location} onChange={event => { setLocation(event.target.value); setPage(1); }} /></label>
      <label><span>Sort</span><select value={sort} onChange={event => { setSort(event.target.value); setPage(1); }}><option value="updated_at">Recently updated</option><option value="created_at">Recently created</option><option value="title">Title</option><option value="status">Status</option></select></label>
      {filtered && <button className="filter-clear" type="button" onClick={clearFilters}>Clear</button>}
    </section>
    <div className="list-summary"><strong>{data.total}</strong> job{data.total === 1 ? '' : 's'}{filtered && <span> matching the current filters</span>}</div>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="job-list">
      {data.items.map(job => <JobRow job={job} key={job.id} />)}
      {!loading && !data.items.length && <div className="page-empty"><Icon name="jobs" size={30} /><h2>{filtered ? 'No matching jobs' : 'No jobs yet'}</h2><p>{filtered ? 'Change or clear the filters to broaden the list.' : 'Create a job to start hiring.'}</p>{filtered && <button className="secondary" onClick={clearFilters}>Clear filters</button>}</div>}
      {loading && <div className="loading-row">Loading jobs…</div>}
    </section>
    <div className="pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * 25 >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div>
  </CandidateShell>;
}
