import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import CandidateShell from '../../../app/layout/CandidateShell';
import Icon from '../../../shared/ui/Icon';
import { api } from '../../../shared/api/api';
import PdfPreview from '../preview/PdfPreview';
import TextCvPreview from '../preview/TextCvPreview';
import CvResults, { Status, duration } from './CvResults';

const finished = status => ['complete', 'failed'].includes(status);

export default function CvLibraryPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const requestedCv = params.get('cv');
  const applicationJobId = params.get('job');
  const [job, setJob] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [reviewOnly, setReviewOnly] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [connected, setConnected] = useState(false);
  const deleteDialog = useRef();
  const busy = job && !finished(job.status);

  useEffect(() => {
    if (!requestedCv) return;
    const controller = new AbortController();
    api('/extractions/' + encodeURIComponent(requestedCv), { signal: controller.signal })
      .then(setJob)
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [requestedCv]);

  const loadJobs = useCallback(async () => {
    try {
      const items = await api('/extractions');
      setJobs(items);
    } catch { /* Health state already communicates connection errors. */ }
  }, []);

  useEffect(() => {
    api('/health').then(() => {
      setConnected(true);
      loadJobs();
    }).catch(() => setConnected(false));
  }, [loadJobs]);

  useEffect(() => {
    if (!job || finished(job.status)) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const next = await api(`/extractions/${job.id}`, { signal: controller.signal });
        setJob(next);
        setJobs(current => [next, ...current.filter(item => item.id !== next.id)]);
        setError('');
      } catch (problem) {
        if (problem.name !== 'AbortError') setError(problem.message);
      }
    }, 1500);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [job]);

  useEffect(() => {
    const dialog = deleteDialog.current;
    if (!dialog) return;
    if (pendingDelete && !dialog.open) dialog.showModal();
    if (!pendingDelete && dialog.open) dialog.close();
  }, [pendingDelete]);

  function openLibrary(onlyReviews = false) {
    if (requestedCv) setParams({}, { replace: true });
    setJob(null);
    setReviewOnly(onlyReviews);
    loadJobs();
  }

  function newExtraction() {
    navigate('/extract');
  }

  function openJob(selected) {
    if (requestedCv) setParams({}, { replace: true });
    setJob(selected);
    setError('');
    setReviewOnly(false);
  }

  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(job.document_profile ?? job.profile, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = job.filename.replace(/\.[^.]+$/, '') + '.json';
    link.click();
    URL.revokeObjectURL(url);
  }

  async function resolveCandidate(path, options) {
    try {
      const response = await api(path, options);
      const resolved = { candidate_id: response.id, candidate_match_status: 'assigned', candidate_match_ids: [] };
      setJob(current => ({ ...current, ...resolved }));
      setJobs(current => current.map(item => item.id === job.id ? { ...item, ...resolved } : item));
      setError('');
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function saveProfile(profile) {
    const updated = await api(`/extractions/${job.id}/profile`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    });
    setJob(updated);
    setJobs(current => [updated, ...current.filter(item => item.id !== updated.id)]);
  }

  async function deleteJob(selected) {
    setPendingDelete(null);
    setDeleting(selected.id);
    setError('');
    try {
      await api(`/extractions/${selected.id}`, { method: 'DELETE' });
      setJobs(current => current.filter(item => item.id !== selected.id));
      if (job?.id === selected.id) openLibrary(false);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setDeleting(null);
    }
  }

  const query = search.trim().toLowerCase();
  const reviewCount = jobs.filter(item => item.candidate_match_status === 'needs_review').length;
  const filteredJobs = jobs.filter(item =>
    (!query || `${item.filename} ${item.status}`.toLowerCase().includes(query)) &&
    (!reviewOnly || item.candidate_match_status === 'needs_review'));

  const previewName = job?.filename;
  const previewSource = job?.source_url;

  const documentWorkspace = <div className="workspace">
    <section className="panel">
      <div className="panel-heading"><h2>Original document</h2>{job && <span className="badge">{job.filename.split('.').pop().toUpperCase()}</span>}</div>
      <div className="document">{previewSource ? (
        previewName.toLowerCase().endsWith('.pdf') ? <PdfPreview source={previewSource} /> : <TextCvPreview source={previewSource} />
      ) : <div className="empty"><h3>No document selected</h3></div>}</div>
    </section>
    <section className="panel">
      <div className="panel-heading"><h2>CV information</h2></div>
      <div className="results"><CvResults job={job} busy={busy} onDownload={download} onSave={saveProfile} onAssign={candidate_id => resolveCandidate(`/documents/${job.document_id || job.id}/assign`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ candidate_id }) })} onCreateCandidate={() => resolveCandidate(`/documents/${job.document_id || job.id}/confirm-new-candidate`, { method: 'POST' })} /></div>
    </section>
  </div>;

  return <CandidateShell>
      <dialog ref={deleteDialog} className="confirm-dialog" onCancel={() => setPendingDelete(null)} onClick={event => { if (event.target === event.currentTarget) setPendingDelete(null); }}>
        {pendingDelete && <><div className="confirm-dialog-content"><h2>Delete {pendingDelete.filename}?</h2><p>The original file and extracted information will be removed from the CV library. This action cannot be undone.</p></div><div className="confirm-dialog-actions"><button className="secondary" autoFocus onClick={() => setPendingDelete(null)}>Cancel</button><button className="danger" onClick={() => deleteJob(pendingDelete)}>Delete CV</button></div></>}
      </dialog>
      {job ? <section className="library-detail">
        <button className="back-link" type="button" onClick={() => openLibrary(false)}><Icon name="arrowLeft" size={15} /> CV library</button>
        <div className="page-heading"><div><h1>{job.filename}</h1><p>Review the original document and its saved information.</p></div><Status value={job.status} /></div>
        {error && <div className="error" role="alert">{error}</div>}
        {applicationJobId && <div className="page-actions">
          <Link className="button secondary" to={'/pipeline?' + new URLSearchParams({ job: applicationJobId })}>Back to pipeline</Link>
          {job.candidate_id
            ? <Link className="button" to={'/pipeline?' + new URLSearchParams({ job: applicationJobId, add: '1', candidate: job.candidate_id, cv: job.document_id })}>Continue application</Link>
            : <span role="status">Confirm the candidate to continue the application.</span>}
        </div>}
        {documentWorkspace}
      </section> : <section className="files-page">
        <header className="page-header"><div><h1>CV library</h1><p>Search every stored CV, review extraction status, and open its candidate record.</p></div><div className="page-actions"><span className={`api-status ${connected ? 'online' : ''}`}><i />{connected ? 'API connected' : 'API unavailable'}</span><Link className="button" to="/extract"><Icon name="upload" />Import CV</Link></div></header>
        <div className="library-toolbar">
          <label className="search-box">
            <span>Search</span>
            <input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search by file name or status" />
          </label>
          <div className="library-filter" role="group" aria-label="CV library filter">
            <button className={!reviewOnly ? 'active' : ''} type="button" onClick={() => setReviewOnly(false)}>All CVs <b>{jobs.length}</b></button>
            <button className={reviewOnly ? 'active' : ''} type="button" disabled={!reviewCount} onClick={() => setReviewOnly(true)}>Needs identity review <b>{reviewCount}</b></button>
          </div>
          <span>{reviewOnly ? `${filteredJobs.length} awaiting identity review` : `${filteredJobs.length} of ${jobs.length} CVs`}</span>
        </div>
        {error && <div className="error" role="alert">{error}</div>}
        <div className="file-list">
          <div className="file-list-head"><span>Name</span><span>Candidate</span><span>Status</span><span>Duration</span><span>Actions</span></div>
          {filteredJobs.map(item => <div className="file-row" key={item.id}>
            <span className="file-name"><strong>{item.filename}</strong>{item.candidate_match_status === 'needs_review' && <small>Identity review required</small>}</span>
            <span className="file-candidate">{item.candidate_id ? <Link to={`/candidates/${item.candidate_id}`}>Open candidate</Link> : <small>Not assigned</small>}</span>
            <Status value={item.status} />
            <span className="duration">{duration(item.seconds)}</span>
            <span className="row-actions">
              <button className="text-button" onClick={() => openJob(item)}>Open</button>
              <button className="delete-button" disabled={!finished(item.status) || deleting === item.id} onClick={() => setPendingDelete(item)}>{deleting === item.id ? 'Deleting…' : 'Delete'}</button>
            </span>
          </div>)}
          {!jobs.length && <div className="library-empty"><Icon name="document" size={32} /><h2>No files yet</h2><p>Your uploaded CVs and extraction results will appear here.</p><button onClick={newExtraction}>Upload your first CV</button></div>}
          {!!jobs.length && !filteredJobs.length && <div className="library-empty"><h2>{reviewOnly ? 'No identity reviews' : 'No matching CVs'}</h2><p>{reviewOnly ? 'Every CV is assigned to a candidate.' : 'Try another file name or status.'}</p></div>}
        </div>
      </section>}
  </CandidateShell>;
}
