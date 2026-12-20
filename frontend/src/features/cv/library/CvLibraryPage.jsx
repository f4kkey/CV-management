import React, { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import CandidateShell from '../../../app/layout/CandidateShell';
import Icon from '../../../shared/ui/Icon';
import { api, jsonOptions } from '../../../shared/api/api';
import { useApiRead } from '../../../shared/api/useApiRead';
import OriginalCv from '../preview/OriginalCv';
import CvResults from './CvResults';

const processing = new Set(['queued', 'reading', 'extracting']);
const pageSize = 25;

function statusLabel(file) {
  if (processing.has(file.status)) return 'Processing';
  if (file.status === 'failed') return 'Extraction failed';
  if (file.candidate_match_status === 'needs_review') return 'Identity review';
  return '';
}

function LibraryDocument({ id, jobId, closeLink, onChanged }) {
  const [revision, setRevision] = useState(0);
  const result = useApiRead('/extractions/' + encodeURIComponent(id), revision);
  const job = result?.data;
  const [error, setError] = useState('');
  const [preview, setPreview] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const dialog = useRef(null);

  useEffect(() => {
    if (!job || !processing.has(job.status)) return;
    const timer = setTimeout(() => setRevision(value => value + 1), 1500);
    return () => clearTimeout(timer);
  }, [result, job]);
  useEffect(() => {
    if (job && !processing.has(job.status)) onChanged();
  }, [job?.status]);
  useEffect(() => {
    if (confirming && !dialog.current.open) dialog.current.showModal();
    if (!confirming && dialog.current?.open) dialog.current.close();
  }, [confirming]);

  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(job.document_profile ?? job.profile, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = job.filename.replace(/\.[^.]+$/, '') + '.json';
    link.click();
    URL.revokeObjectURL(url);
  }

  async function resolveCandidate(path, options) {
    setError('');
    try {
      await api(path, options);
      setRevision(value => value + 1);
      onChanged();
    } catch (problem) { setError(problem.message); }
  }

  async function saveProfile(profile) {
    await api(`/extractions/${id}/profile`, jsonOptions('PATCH', profile));
    setRevision(value => value + 1);
    onChanged();
  }

  async function remove() {
    setDeleting(true);
    setError('');
    try {
      await api(`/extractions/${id}`, { method: 'DELETE' });
      onChanged(true);
    } catch (problem) {
      setError(problem.message);
      setConfirming(false);
    } finally { setDeleting(false); }
  }

  const documentPath = '/documents/' + (job?.document_id || id);
  const pipeline = jobId ? '/pipeline?' + new URLSearchParams({ job: jobId }) : '';
  return <aside className="library-inspector" aria-label="Selected CV">
    <Link className="back-link" to={closeLink}><Icon name="arrowLeft" size={15} /> Back to CV library</Link>
    {result?.error && <p className="error" role="alert">{result.error.message}{' '}
      <button className="text-button" onClick={() => setRevision(value => value + 1)}>Retry</button></p>}
    {!result && <p role="status">Loading CV…</p>}
    {job && <>
      <div className="library-inspector-heading">
        <h2>{job.filename}</h2>
        <details className="workspace-menu"><summary aria-label="CV actions">⋯</summary><div>
          <button className="danger-text" disabled={processing.has(job.status)} onClick={() => setConfirming(true)}>Delete</button>
        </div></details>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {pipeline && <div className="page-actions library-return">
        <Link className="button secondary" to={pipeline}>Back to pipeline</Link>
        {job.candidate_id && job.document_id
          ? <Link className="button" to={'/jobs/' + encodeURIComponent(jobId) + '/candidates/add?' + new URLSearchParams({
            candidate: job.candidate_id, cv: job.document_id,
          })}>Continue application</Link>
          : <span>Confirm the candidate to continue the application.</span>}
      </div>}
      {job.source_url && <button type="button" className="text-button" aria-expanded={preview}
        onClick={() => setPreview(value => !value)}>{preview ? 'Hide original' : 'View original'}</button>}
      {preview && job.source_url && <OriginalCv filename={job.filename} source={job.source_url} />}
      <div className="results library-results"><CvResults job={job} busy={processing.has(job.status)} onDownload={download} onSave={saveProfile}
        onAssign={candidate_id => resolveCandidate(documentPath + '/assign', jsonOptions('POST', { candidate_id }))}
        onCreateCandidate={() => resolveCandidate(documentPath + '/confirm-new-candidate', { method: 'POST' })} /></div>
      <dialog className="confirm-dialog" ref={dialog} aria-labelledby="library-delete-title"
        onCancel={event => { event.preventDefault(); if (!deleting) setConfirming(false); }}>
        <div className="confirm-dialog-content"><h2 id="library-delete-title">Delete {job.filename}?</h2>
          <p>The original file and extracted information will be removed from the CV library.</p></div>
        <div className="confirm-dialog-actions">
          <button className="secondary" autoFocus disabled={deleting} onClick={() => setConfirming(false)}>Cancel</button>
          <button className="danger" disabled={deleting} onClick={remove}>{deleting ? 'Deleting…' : 'Delete CV'}</button>
        </div>
      </dialog>
    </>}
  </aside>;
}

export default function CvLibraryPage() {
  const [params, setParams] = useSearchParams();
  const id = params.get('cv');
  const jobId = params.get('job');
  const status = params.get('status') || '';
  const search = params.get('q') || '';
  const page = Math.max(1, Number.parseInt(params.get('page'), 10) || 1);
  const [query, setQuery] = useState(search);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search), 200);
    return () => clearTimeout(timer);
  }, [search]);
  const filter = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (query.trim()) filter.set('q', query.trim());
  if (status) filter.set('status', status);
  const result = useApiRead(query === search ? '/extractions/library?' + filter : null, revision);
  const files = result?.data;
  const listParams = new URLSearchParams(params);
  listParams.delete('cv');
  listParams.delete('job');
  const closeLink = '/cvs' + (listParams.size ? '?' + listParams : '');

  function update(values) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }
  useEffect(() => {
    if (files && page > 1 && files.total <= (page - 1) * pageSize) update({ page: Math.max(1, Math.ceil(files.total / pageSize)) });
  }, [files, page]);

  return <CandidateShell>
    <header className="page-header library-header"><h1>CV library</h1>
      <Link className="button" to="/extract"><Icon name="upload" />Import CV</Link>
    </header>
    <div className={'library-browser' + (id ? ' library-browser-inspecting' : '')}>
      <section className="library-list-panel" aria-label="CV files">
        <div className="library-toolbar">
          <label className="search-control"><Icon name="search" /><span className="sr-only">Search CVs</span>
            <input value={search} onChange={event => update({ q: event.target.value, page: null })} placeholder="Search CV or candidate" /></label>
          <label><span className="sr-only">Status</span><select value={status} onChange={event => update({ status: event.target.value, page: null })}>
            <option value="">All statuses</option><option value="needs_review">Needs identity review</option>
            <option value="processing">Processing</option><option value="failed">Extraction failed</option>
          </select></label>
        </div>
        {!result && <p role="status">Loading CVs…</p>}
        {result?.error && <p className="error" role="alert">{result.error.message}{' '}
          <button className="text-button" onClick={() => setRevision(value => value + 1)}>Retry</button></p>}
        <div className="file-list library-file-list">
          <div className="library-file-head"><span>File</span><span>Candidate</span><span>Status</span></div>
          {files?.items.map(file => <div className={'file-row library-file-row' + (id === file.id ? ' selected' : '')} key={file.id}>
            <Link to={'/cvs?' + new URLSearchParams({ ...Object.fromEntries(listParams), cv: file.id })}
              aria-current={file.id === id ? 'true' : undefined}>{file.filename}</Link>
            <span>{file.candidate_id ? <Link to={'/candidates/' + encodeURIComponent(file.candidate_id)}>
              {file.candidate_name || 'Unnamed candidate'}</Link> : '—'}</span>
            <span>{statusLabel(file) || '—'}</span>
          </div>)}
          {files?.total === 0 && <p className="library-list-empty">{search || status ? 'No matching CVs.' : 'No files yet.'}</p>}
        </div>
        {files && (page > 1 || files.total > pageSize) && <nav className="pagination" aria-label="CV pages">
          <button className="secondary" disabled={page === 1} onClick={() => update({ page: page - 1 })}>Previous</button>
          <span>Page {page}</span><button className="secondary" disabled={page * pageSize >= files.total} onClick={() => update({ page: page + 1 })}>Next</button>
        </nav>}
      </section>
      {id && <LibraryDocument key={id} id={id} jobId={jobId} closeLink={closeLink} onChanged={close => {
        setRevision(value => value + 1);
        if (close) setParams(current => {
          const next = new URLSearchParams(current);
          if (next.get('cv') === id) {
            next.delete('cv');
            next.delete('job');
          }
          return next;
        }, { replace: true });
      }} />}
    </div>
  </CandidateShell>;
}
