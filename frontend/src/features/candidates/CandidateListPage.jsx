import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import { useApiRead } from '../../shared/api/useApiRead';
import CandidateShell from '../../app/layout/CandidateShell';
import Icon from '../../shared/ui/Icon';

const pageSize = 25;

function useJobOptions() {
  const [result, setResult] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const options = { signal: controller.signal };
      const query = '/jobs?page_size=100&sort=title&direction=asc&page=';
      const first = await api(query + '1', options);
      const jobs = [...first.items];
      for (let page = 2; page <= Math.ceil(first.total / first.page_size); page += 1) {
        jobs.push(...(await api(query + page, options)).items);
      }
      if (!controller.signal.aborted) setResult({ jobs });
    }
    load().catch(error => { if (!controller.signal.aborted) setResult({ error }); });
    return () => controller.abort();
  }, []);
  return result;
}

function CreateCandidateDialog({ onClose, onCreated }) {
  const dialog = useRef(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { dialog.current.showModal(); }, []);

  async function create(event) {
    event.preventDefault();
    if (saving) return;
    const fields = new FormData(event.currentTarget);
    const fullName = fields.get('full_name').trim();
    const email = fields.get('email').trim();
    if (!fullName) { setError('Enter a full name.'); return; }
    setSaving(true);
    setError('');
    try {
      const candidate = await api('/candidates', jsonOptions('POST', {
        profile: { personal_information: { full_name: fullName, emails: email ? [email] : [] } },
      }));
      onCreated(candidate);
    } catch (problem) { setError(problem.message); }
    finally { setSaving(false); }
  }

  return <dialog className="confirm-dialog" ref={dialog} aria-labelledby="candidate-create-title"
    onCancel={event => { event.preventDefault(); if (!saving) onClose(); }}>
    <form onSubmit={create}>
      <div className="confirm-dialog-content">
        <h2 id="candidate-create-title">Create candidate</h2>
        <label>Full name<input name="full_name" required maxLength={255} autoFocus /></label>
        <label>Email (optional)<input name="email" type="email" maxLength={255} /></label>
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      <div className="confirm-dialog-actions">
        <button type="button" className="secondary" onClick={onClose} disabled={saving}>Cancel</button>
        <button disabled={saving}>{saving ? 'Creating…' : 'Create candidate'}</button>
      </div>
    </form>
  </dialog>;
}

export default function CandidateListPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const [revision, setRevision] = useState(0);
  const options = useJobOptions();
  const job = params.get('job') || '';
  const stage = job ? params.get('stage') || '' : '';
  const stages = useApiRead(job ? '/jobs/' + encodeURIComponent(job) + '/stages' : null);
  const query = params.get('q') || '';
  const skill = params.get('skill') || '';
  const location = params.get('location') || '';
  const sort = params.get('sort') || 'updated_at';
  const page = Math.max(1, Number.parseInt(params.get('page'), 10) || 1);
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 200);
    return () => clearTimeout(timer);
  }, [query]);
  const request = new URLSearchParams({ archived: 'false', page: String(page), page_size: String(pageSize), sort });
  for (const [key, value] of Object.entries({ q: debouncedQuery.trim(), skill: skill.trim(), location: location.trim(), job_id: job, stage_id: stage })) {
    if (value) request.set(key, value);
  }
  const result = useApiRead(query === debouncedQuery ? '/candidates?' + request : null, revision);
  const data = result?.data;
  const listParams = new URLSearchParams(params);
  for (const key of ['directory', 'tab', 'document', 'applicationsPage']) listParams.delete(key);

  function update(values) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  function rowLink(id) {
    const next = new URLSearchParams(listParams);
    if (job) next.set('tab', 'applications');
    return '/candidates/' + encodeURIComponent(id) + (next.size ? '?' + next : '');
  }

  const filtered = query || skill || location || job || sort !== 'updated_at';
  return <CandidateShell>
    <header className="page-header candidate-directory-header">
      <h1>Candidates</h1>
      <div className="page-actions">
        <button className="secondary" onClick={() => setCreating(true)}>Create manually</button>
        <Link className="button" to="/extract"><Icon name="upload" />Import CV</Link>
      </div>
    </header>
    {creating && <CreateCandidateDialog onClose={() => setCreating(false)} onCreated={candidate => {
      setCreating(false); setRevision(value => value + 1); navigate(rowLink(candidate.id));
    }} />}
    <div className="candidate-directory">
      <section className="candidate-directory-list" aria-label="Candidate list">
        <section className="directory-filters" aria-label="Candidate filters">
          <label className="search-control"><Icon name="search" /><span className="sr-only">Search candidates</span>
            <input placeholder="Search name or email" value={query} onChange={event => update({ q: event.target.value, page: null })} />
          </label>
          <label><select aria-label="Job" value={job}
            onChange={event => update({ job: event.target.value, stage: null, page: null })}>
            <option value="">All jobs</option>
            {job && !options?.jobs?.some(item => item.id === job) && <option value={job}>Selected job</option>}
            {options?.jobs?.map(item => <option key={item.id} value={item.id}>{item.title}{item.department ? ' · ' + item.department : ''}</option>)}
          </select></label>
          {job && <label><select aria-label="Stage" value={stage}
            onChange={event => update({ stage: event.target.value, page: null })}>
            <option value="">All stages</option>
            {stage && !stages?.data?.some(item => item.id === stage) && <option value={stage}>Selected stage</option>}
            {stages?.data?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>}
          {filtered && <button type="button" className="text-button" onClick={() => update({
            q: null, skill: null, location: null, sort: null, page: null, job: null, stage: null,
          })}>Clear filters</button>}
        </section>
        {(options?.error || stages?.error) && <p className="error" role="alert">{(options?.error || stages?.error).message}</p>}
        {result?.error && <p className="error" role="alert">{result.error.message}{' '}
          <button className="text-button" onClick={() => setRevision(value => value + 1)}>Retry</button></p>}
        {!result && <p role="status">Loading candidates…</p>}
        <div className="directory-table">
          <div className="directory-row directory-table-head" aria-hidden="true">
            <span>Candidate</span><span>Contact</span><span>Location</span><span>{job ? 'Stage' : 'Applications'}</span>
          </div>
          {data?.items.map(candidate => {
            const application = candidate.job_application;
            return <Link className="candidate-row directory-row" to={rowLink(candidate.id)} key={candidate.id}>
              <span><strong>{candidate.full_name || 'Unnamed candidate'}</strong>
                {candidate.current_position && <small>{candidate.current_position}</small>}</span>
              <span className="directory-contact">{candidate.primary_email || candidate.primary_phone || '—'}</span>
              <span className="directory-location">{candidate.location || '—'}</span>
              <span>{job ? (application?.status === 'active' ? application.stage_name : application?.status) || '—'
                : candidate.application_count ?? 0}</span>
            </Link>;
          })}
          {data?.total === 0 && <p className="directory-empty">{filtered ? 'No matching candidates.' : 'No candidates yet.'}</p>}
        </div>
        {data && (page > 1 || data.total > pageSize) && <nav className="pagination" aria-label="Candidate pages">
          <button className="secondary" disabled={page === 1} onClick={() => update({ page: page - 1 })}>Previous</button>
          <span>Page {page}</span>
          <button className="secondary" disabled={page * pageSize >= data.total} onClick={() => update({ page: page + 1 })}>Next</button>
        </nav>}
      </section>
    </div>
  </CandidateShell>;
}
