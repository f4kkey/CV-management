import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import Icon from '../../shared/ui/Icon';
import CandidateShell from '../../app/layout/CandidateShell';
import { api, jsonOptions } from '../../shared/api/api';
import { useApiRead } from '../../shared/api/useApiRead';
import { candidateName, PageCheckbox } from './StageSelection';

const pageSize = 25;
const limit = 100;
const processing = new Set(['queued', 'reading', 'extracting']);

function CandidateCvPicker({ person, document, onSelect, disabled }) {
  const record = useApiRead('/candidates/' + encodeURIComponent(person.id));
  const documents = record?.data?.documents?.filter(item => !processing.has(item.extraction_status)) || [];
  return <div className="intake-cv-picker">
    {record?.error ? <p className="error" role="alert">{record.error.message}</p> : !record
      ? <p role="status">Loading CVs…</p>
      : <label>CV for {candidateName(person)} (optional)
        <select value={document?.id || ''} onChange={event => onSelect(documents.find(item => item.id === event.target.value))}
          disabled={disabled}>
          <option value="">Add CV later</option>
          {documents.map(item => <option key={item.id} value={item.id}>{item.filename}</option>)}
        </select>
      </label>}
  </div>;
}

export default function AddCandidatesPage() {
  const { jobId } = useParams();
  return <Intake key={jobId} jobId={jobId} />;
}

function Intake({ jobId }) {
  const [params] = useSearchParams();
  const importedCandidate = params.get('candidate');
  const importedCv = params.get('cv');
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [selection, setSelection] = useState(new Map());
  const [editingCv, setEditingCv] = useState(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  const jobPath = '/jobs/' + encodeURIComponent(jobId);
  const pipeline = '/pipeline?' + new URLSearchParams({ job: jobId });
  const job = useApiRead(jobPath, revision);
  const stages = useApiRead(jobPath + '/stages', revision);
  const initial = stages?.data?.find(stage => stage.active !== false && stage.is_initial);
  const canAdd = job?.data?.status === 'open' && Boolean(initial);
  const importedPath = importedCandidate ? '/candidates/' + encodeURIComponent(importedCandidate) : null;
  const imported = useApiRead(importedPath);
  const importedApplications = useApiRead(importedPath && importedPath + '/applications?' + new URLSearchParams({ job_id: jobId }));
  const existingImport = importedApplications?.data?.items.find(item => item.job.id === jobId);
  const firstImport = useRef(false);

  useEffect(() => {
    if (firstImport.current || !imported?.data || !importedApplications?.data) return;
    firstImport.current = true;
    if (imported.data.archived_at || existingImport) return;
    const person = imported.data;
    const document = person.documents?.find(item => item.id === importedCv && !processing.has(item.extraction_status));
    setSelection(current => new Map(current).set(person.id, { person, document }));
  }, [imported, importedApplications, existingImport, importedCv]);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 200);
    return () => clearTimeout(timer);
  }, [query]);
  const filter = new URLSearchParams({ for_job_id: jobId, page: String(page), page_size: String(pageSize) });
  if (search.trim()) filter.set('q', search.trim());
  const result = useApiRead(canAdd && query === search ? '/candidates?' + filter : null, revision);
  const people = result?.data?.items || [];
  const eligible = people.filter(person => !person.job_application);
  const pageSelected = eligible.filter(person => selection.has(person.id)).length;
  const back = initial ? pipeline + '&stage=' + encodeURIComponent(initial.id) : pipeline;

  function toggle(person) {
    setSelection(current => {
      const next = new Map(current);
      if (next.has(person.id)) next.delete(person.id);
      else if (next.size < limit) next.set(person.id, { person });
      return next;
    });
  }

  function togglePage() {
    setSelection(current => {
      const next = new Map(current);
      for (const person of eligible) {
        if (pageSelected === eligible.length) next.delete(person.id);
        else if (!next.has(person.id) && next.size < limit) next.set(person.id, { person });
      }
      return next;
    });
  }

  async function submit() {
    if (!canAdd || !selection.size || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setSaving(true);
    setError('');
    const candidates = Array.from(selection.values(), ({ person, document }) => ({
      candidate_id: person.id, cv_document_id: document?.id || null,
    }));
    try {
      const saved = await api(jobPath + '/applications/bulk-add', {
        ...jsonOptions('POST', { candidates }), signal: controller.signal,
      });
      if (!controller.signal.aborted) navigate(pipeline + '&stage=' + encodeURIComponent(saved.stage_id), {
        replace: true, state: { intake: { count: saved.created_count, stage: initial.name } },
      });
    } catch (problem) {
      if (!controller.signal.aborted) {
        setError(problem.message);
        if (problem.status === 409) setRevision(value => value + 1);
      }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }

  const importLink = '/extract?' + new URLSearchParams({ job: jobId });
  const loadError = job?.error || stages?.error;
  return <CandidateShell>
    <Link className="back-link" to={back}>‹ Back to pipeline</Link>
    <header className="page-header">
      <div><h1>Add candidates</h1>{job?.data && <p>{job.data.title}{initial && ' · ' + initial.name}</p>}</div>
      {canAdd && <Link className="button secondary" to={importLink}>Import CV</Link>}
    </header>
    {loadError && <p className="error" role="alert">{loadError.message}</p>}
    {!loadError && (!job || !stages) && <p role="status">Loading hiring steps…</p>}
    {job?.data && stages?.data && !canAdd && <p>Open this job and configure its first stage before adding candidates.</p>}
    {canAdd && <section className="intake-directory" aria-label="Candidates to add">
      <div className="intake-search">
        <label className="search-control"><Icon name="search" /><span className="sr-only">Search candidates</span><input value={query} disabled={saving} placeholder="Name, email or skills" onChange={event => {
          setQuery(event.target.value); setPage(1);
        }} /></label>
      </div>
      {existingImport && <p className="archive-banner">This candidate already has an application.{' '}
        <Link to={pipeline + '&application=' + encodeURIComponent(existingImport.id)}>Open existing application</Link></p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!result && <p role="status">Loading candidates…</p>}
      {result?.error && <div className="error" role="alert">{result.error.message}{' '}
        <button type="button" className="text-button" onClick={() => setRevision(value => value + 1)}>Retry</button></div>}
      {people.length > 0 && <div className="intake-table">
        <div className="intake-row intake-table-heading">
          <PageCheckbox count={pageSelected} total={eligible.length} onChange={togglePage} disabled={saving} />
          <strong>Candidate</strong><strong>Contact</strong><strong>Application</strong>
        </div>
        {people.map(person => <div className="intake-row" key={person.id}>
          <input type="checkbox" aria-label={'Select ' + candidateName(person)} checked={selection.has(person.id)}
            disabled={saving || !!person.job_application || (selection.size >= limit && !selection.has(person.id))}
            onChange={() => toggle(person)} />
          <div><strong>{candidateName(person)}</strong>{person.current_position && <small>{person.current_position}</small>}</div>
          <span className="intake-contact">{person.primary_email || person.primary_phone || '—'}</span>
          {person.job_application
            ? <Link to={pipeline + '&application=' + encodeURIComponent(person.job_application.id)}>Already in this job</Link>
            : <span>—</span>}
        </div>)}
      </div>}
      {result?.data?.total === 0 && <p className="directory-empty">No matching candidates.</p>}
      {(page > 1 || result?.data?.total > pageSize) && <nav className="pagination" aria-label="Candidate pages">
        <button className="secondary" disabled={saving || page === 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page}</span>
        <button className="secondary" disabled={saving || !result?.data || page * pageSize >= result.data.total}
          onClick={() => setPage(page + 1)}>Next</button>
      </nav>}
      {selection.size > 0 && <details className="intake-selection">
        <summary>Review selected candidates ({selection.size})</summary>
        <ul>{Array.from(selection.values(), ({ person, document }) => <li key={person.id}>
          <div><strong>{candidateName(person)}</strong>{document && <small>{document.filename}</small>}</div>
          <button className="text-button" disabled={saving} onClick={() => setEditingCv(editingCv === person.id ? null : person.id)}>
            {editingCv === person.id ? 'Done' : document ? 'Change CV' : 'Choose CV'}
          </button>
          <button className="text-button" aria-label={'Remove ' + candidateName(person)} disabled={saving}
            onClick={() => toggle(person)}>Remove</button>
          {editingCv === person.id && <CandidateCvPicker person={person} document={document} disabled={saving}
            onSelect={next => setSelection(items => new Map(items).set(person.id, { person, document: next }))} />}
        </li>)}</ul>
      </details>}
      <footer className="bulk-action-bar">
        <strong aria-live="polite">{selection.size} selected</strong>
        <button className="text-button" disabled={!selection.size || saving} onClick={() => setSelection(new Map())}>Clear selection</button>
        <button disabled={!selection.size || saving} onClick={submit}>{saving ? 'Adding…' : 'Add selected candidates'}</button>
      </footer>
    </section>}
  </CandidateShell>;
}
