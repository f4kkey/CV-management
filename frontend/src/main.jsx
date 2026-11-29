import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, Route, Routes, useNavigate } from 'react-router-dom';
import PdfPreview from './PdfPreview';
import CandidateListPage from './CandidateListPage';
import CandidateDetailPage from './CandidateDetailPage';
import JobListPage from './JobListPage';
import JobDetailPage from './JobDetailPage';
import CandidateShell from './CandidateShell';
import OverviewPage from './OverviewPage';
import PipelinePage from './PipelinePage';
import Icon from './Icon';
import './style.css';

const labels = {
  personal_information: 'Personal information', full_name: 'Full name', emails: 'Email',
  phones: 'Phone', linkedin_url: 'LinkedIn', portfolio_url: 'Portfolio',
  work_experience: 'Work experience', field_of_study: 'Field of study',
  raw_name: 'Skill', job_title: 'Job title', company: 'Employer',
  institution: 'Institution', degree: 'Degree', location: 'Location',
  start_date: 'Start date', end_date: 'End date', issue_date: 'Issued',
  expiration_date: 'Expires', is_current: 'Current position',
};
const label = key => labels[key] || key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());
const hidden = new Set(['schema_version', 'evidence', 'normalized_name', 'extraction_warnings']);
const finished = status => ['complete', 'failed'].includes(status);
const present = value => value !== null && value !== undefined && value !== '' &&
  (Array.isArray(value) ? value.some(present) : typeof value === 'object'
    ? Object.entries(value).some(([key, item]) => !hidden.has(key) && present(item))
    : value !== false);

const itemTemplates = {
  skills: { raw_name: '', normalized_name: null },
  work_experience: { job_title: null, company: null, location: null, start_date: null, end_date: null, is_current: false, description: [], evidence: null },
  education: { institution: null, degree: null, field_of_study: null, start_date: null, end_date: null, grade: null, evidence: null },
  projects: { name: null, description: null, technologies: [], url: null },
  certifications: { name: null, issuer: null, issue_date: null, expiration_date: null, credential_id: null },
  languages: { name: '', proficiency: null },
};

const clone = value => JSON.parse(JSON.stringify(value));
const duration = seconds => {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 60) return `${Number(seconds.toFixed(1))} s`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
};
const multiline = new Set(['summary', 'description']);

async function responseJson(response) {
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.message || 'The request could not be completed.');
  return data;
}

function Fields({ value }) {
  if (Array.isArray(value)) {
    if (!value.length) return <p className="missing">Not provided</p>;
    if (value.every(item => item && typeof item === 'object' && item.raw_name)) {
      return <div className="chips">{value.map((item, index) => <span key={index}>{item.raw_name}</span>)}</div>;
    }
    if (value.every(item => typeof item !== 'object')) {
      return <div className="chips">{value.map((item, index) => <span key={index}>{String(item)}</span>)}</div>;
    }
    return <div className="records">{value.map((item, index) => <div className="record" key={index}><Fields value={item} /></div>)}</div>;
  }
  if (value && typeof value === 'object') {
    return <dl>{Object.entries(value).filter(([key, item]) => !hidden.has(key) && present(item)).map(([key, item]) =>
      <div className="field" key={key}><dt>{label(key)}</dt><dd><Fields value={item} /></dd></div>)}</dl>;
  }
  return <span>{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value ?? 'Not provided')}</span>;
}

function Editor({ value, onChange, fieldKey, sectionKey }) {
  if (Array.isArray(value)) {
    const rootTemplate = fieldKey === sectionKey ? itemTemplates[sectionKey] : null;
    const objectList = Boolean(rootTemplate) || value.some(item => item && typeof item === 'object');
    return <div className="editor-list">
      {value.map((item, index) => <div className={objectList ? 'record editor-record' : 'array-row'} key={index}>
        <Editor
          value={item}
          fieldKey={fieldKey}
          sectionKey={sectionKey}
          onChange={next => onChange(value.map((current, itemIndex) => itemIndex === index ? next : current))}
        />
        <button className="remove-button" type="button" aria-label={`Remove ${label(fieldKey)} ${index + 1}`} onClick={() => onChange(value.filter((_, itemIndex) => itemIndex !== index))}><Icon name="close" size={15} /></button>
      </div>)}
      <button className="add-button" type="button" onClick={() => onChange([...value, clone(rootTemplate || '')])}><Icon name="plus" size={14} /> Add {label(fieldKey).replace(/s$/, '')}</button>
    </div>;
  }
  if (value && typeof value === 'object') {
    return <div className="editor-fields">{Object.entries(value).filter(([key]) => !hidden.has(key)).map(([key, item]) =>
      <div className="editor-field" key={key}>
        <span>{label(key)}</span>
        <Editor value={item} fieldKey={key} sectionKey={sectionKey} onChange={next => onChange({ ...value, [key]: next })} />
      </div>)}</div>;
  }
  if (typeof value === 'boolean') {
    return <input type="checkbox" checked={value} onChange={event => onChange(event.target.checked)} />;
  }
  const control = {
    value: value ?? '',
    onChange: event => onChange(event.target.value || null),
    'aria-label': label(fieldKey),
  };
  return multiline.has(fieldKey) ? <textarea rows={4} {...control} /> : <input type="text" {...control} />;
}

function Status({ value }) {
  return <span className={`status status-${value}`}><i />{label(value)}</span>;
}

const normalizeEmail = value => value?.trim().toLowerCase() || null;
const normalizePhone = value => value?.replace(/\D/g, '') || null;

function CandidateMatches({ job, onAssign, onCreateCandidate }) {
  const [matches, setMatches] = useState([]);
  const [loading, setLoading] = useState(true);
  const ids = job.candidate_match_ids || [];
  const idsKey = ids.join(',');

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all(ids.map(id => fetch(`/api/candidates/${id}`).then(responseJson)
      .catch(() => ({ id, full_name: 'Candidate record unavailable' }))))
      .then(items => { if (active) setMatches(items); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [idsKey]);

  const personal = job.profile?.personal_information || {};
  const emails = new Set((personal.emails || []).map(normalizeEmail).filter(Boolean));
  const phones = new Set((personal.phones || []).map(normalizePhone).filter(Boolean));
  const evidence = candidate => {
    const reasons = [];
    if (emails.has(normalizeEmail(candidate.primary_email))) reasons.push('email');
    if (phones.has(normalizePhone(candidate.primary_phone))) reasons.push('phone');
    return reasons.length ? `Matching ${reasons.join(' and ')}` : 'Matching contact information';
  };

  return <section className="identity-review" aria-labelledby="identity-review-title">
    <div className="identity-review-heading">
      <div><span>Identity review required</span><h3 id="identity-review-title">Is this an existing candidate?</h3><p>The CV shares contact information with an existing profile. Confirm the person before attaching it.</p></div>
      <strong>{ids.length} possible {ids.length === 1 ? 'match' : 'matches'}</strong>
    </div>
    <div className="candidate-match-list" aria-live="polite">
      {loading && <p className="match-loading">Loading candidate details…</p>}
      {!loading && matches.map(candidate => <article key={candidate.id}>
        <span className="avatar">{(candidate.full_name || '?')[0].toUpperCase()}</span>
        <div><h4>{candidate.full_name || 'Unnamed candidate'}</h4><p>{candidate.primary_email || candidate.primary_phone || 'Contact details unavailable'}</p><small>{evidence(candidate)}</small></div>
        <button type="button" onClick={() => onAssign(candidate.id)}>Assign this CV</button>
      </article>)}
    </div>
    <div className="identity-review-footer"><span>None of these people?</span><button className="secondary" type="button" onClick={onCreateCandidate}>Create a separate candidate</button></div>
  </section>;
}

function Results({ job, busy, onDownload, onSave, onAssign, onCreateCandidate }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    setEditing(false);
    setDraft(null);
    setMessage('');
  }, [job?.id]);

  if (!job?.profile) {
    return <div className="empty">
      <h3>{busy ? 'Reading CV…' : job?.status === 'failed' ? 'Extraction failed' : 'No results'}</h3>
      {job?.error && <p>{job.error}</p>}
    </div>;
  }

  return <>
    <div className="result-actions">
      <div className="result-meta"><Status value={job.status} /><span>Extraction time <strong>{duration(job.seconds)}</strong></span></div>
      <div className="edit-actions">
        {editing ? <>
          <button className="secondary compact" type="button" disabled={saving} onClick={() => { setEditing(false); setDraft(null); setMessage(''); }}>Cancel</button>
          <button className="compact" type="button" disabled={saving} onClick={async () => {
            setSaving(true);
            setMessage('');
            try {
              await onSave(draft);
              setEditing(false);
              setDraft(null);
              setMessage('Saved');
            } catch (problem) {
              setMessage(problem.message);
            } finally {
              setSaving(false);
            }
          }}>{saving ? 'Saving…' : 'Save changes'}</button>
        </> : <>
          <button className="text-button" type="button" onClick={() => { setDraft(clone(job.profile)); setEditing(true); setMessage(''); }}>Edit</button>
          <button className="text-button" type="button" onClick={onDownload}>Export JSON <Icon name="download" size={14} /></button>
        </>}
      </div>
    </div>
    {job.candidate_match_status === 'needs_review' && <CandidateMatches job={job} onAssign={onAssign} onCreateCandidate={onCreateCandidate} />}
    {job.candidate_id && <Link className="candidate-result-link" to={`/candidates/${job.candidate_id}`}>Open candidate profile</Link>}
    {message && <p className={message === 'Saved' ? 'save-message' : 'save-message save-error'} role="status">{message}</p>}
    {Object.entries(job.profile).filter(([key, value]) => !hidden.has(key) && (editing || present(value))).map(([key, value]) =>
      <section className="result-section" key={key}>
        <h3>{label(key)}{Array.isArray(value) && <span className="count">{value.length}</span>}</h3>
        {editing
          ? <Editor value={draft[key]} fieldKey={key} sectionKey={key} onChange={next => setDraft(current => ({ ...current, [key]: next }))} />
          : present(value) ? <Fields value={value} /> : <p className="missing">Not provided / not extracted</p>}
      </section>)}
  </>;
}

function ExtractionPage({ mode }) {
  const navigate = useNavigate();
  const libraryMode = mode === 'library';
  const [file, setFile] = useState(null);
  const [text, setText] = useState('');
  const [job, setJob] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [search, setSearch] = useState('');
  const [reviewOnly, setReviewOnly] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [connected, setConnected] = useState(false);
  const input = useRef();
  const deleteDialog = useRef();
  const busy = sending || (job && !finished(job.status));

  useEffect(() => {
    setFile(null);
    setText('');
    setJob(null);
    setReviewOnly(false);
    setError('');
  }, [libraryMode]);

  const loadJobs = useCallback(async () => {
    try {
      const items = await fetch('/api/extractions').then(responseJson);
      setJobs(items);
    } catch { /* Health state already communicates connection errors. */ }
  }, []);

  useEffect(() => {
    fetch('/api/health').then(responseJson).then(() => {
      setConnected(true);
      loadJobs();
    }).catch(() => setConnected(false));
  }, [loadJobs]);

  useEffect(() => {
    let active = true;
    setText('');
    if (file && !file.name.toLowerCase().endsWith('.pdf')) {
      file.text().then(value => { if (active) setText(value); });
    } else if (!file && job && !job.filename.toLowerCase().endsWith('.pdf')) {
      fetch(job.source_url).then(response => response.text()).then(value => { if (active) setText(value); }).catch(() => { });
    }
    return () => { active = false; };
  }, [file, job?.id]);

  useEffect(() => {
    if (!job || finished(job.status)) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const next = await fetch(`/api/extractions/${job.id}`, { signal: controller.signal }).then(responseJson);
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

  function choose(selected) {
    if (!selected || busy) return;
    if (!/\.(pdf|txt|md)$/i.test(selected.name)) return setError('Choose a PDF, TXT or Markdown file.');
    if (!selected.size || selected.size > 25 * 1024 * 1024) return setError('Choose a non-empty file up to 25 MB.');
    setFile(selected);
    setJob(null);
    setError('');
    setReviewOnly(false);
  }

  function openLibrary(onlyReviews = false) {
    setFile(null);
    setText('');
    setJob(null);
    setReviewOnly(onlyReviews);
    loadJobs();
  }

  function newExtraction() {
    navigate('/extract');
  }

  function openJob(selected) {
    setFile(null);
    setJob(selected);
    setError('');
    setReviewOnly(false);
  }

  async function extract() {
    setSending(true);
    setError('');
    setJob(null);
    try {
      const form = new FormData();
      form.append('file', file);
      const created = await fetch('/api/extractions', { method: 'POST', body: form }).then(responseJson);
      setJob(created);
      setJobs(current => [created, ...current.filter(item => item.id !== created.id)]);
      setConnected(true);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setSending(false);
    }
  }

  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(job.profile, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = job.filename.replace(/\.[^.]+$/, '') + '.json';
    link.click();
    URL.revokeObjectURL(url);
  }

  async function resolveCandidate(path, options) {
    try {
      const response = await fetch(`/api${path}`, options).then(responseJson);
      const resolved = { candidate_id: response.id, candidate_match_status: 'assigned', candidate_match_ids: [] };
      setJob(current => ({ ...current, ...resolved }));
      setJobs(current => current.map(item => item.id === job.id ? { ...item, ...resolved } : item));
      setError('');
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function saveProfile(profile) {
    const updated = await fetch(`/api/extractions/${job.id}/profile`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    }).then(responseJson);
    setJob(updated);
    setJobs(current => [updated, ...current.filter(item => item.id !== updated.id)]);
  }

  async function deleteJob(selected) {
    setPendingDelete(null);
    setDeleting(selected.id);
    setError('');
    try {
      const response = await fetch(`/api/extractions/${selected.id}`, { method: 'DELETE' });
      if (!response.ok) await responseJson(response);
      setJobs(current => current.filter(item => item.id !== selected.id));
      if (job?.id === selected.id) {
        setFile(null);
        setText('');
        setJob(null);
      }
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

  const previewName = file?.name || job?.filename;
  const previewSource = previewName?.toLowerCase().endsWith('.pdf')
    ? (file || job.source_url)
    : null;

  const documentWorkspace = <div className="workspace">
    <section className="panel">
      <div className="panel-heading"><h2>Original document</h2>{(file || job) && <span className="badge">{(file?.name || job.filename).split('.').pop().toUpperCase()}</span>}</div>
      <div className="document">{previewSource ? <PdfPreview key={file ? file.name + file.lastModified : job.id} source={previewSource} /> : text ? <pre>{text}</pre> : <div className="empty"><h3>No document selected</h3></div>}</div>
    </section>
    <section className="panel">
      <div className="panel-heading"><h2>Extracted information</h2></div>
      <div className="results"><Results job={job} busy={busy} onDownload={download} onSave={saveProfile} onAssign={candidate_id => resolveCandidate(`/documents/${job.id}/assign`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ candidate_id }) })} onCreateCandidate={() => resolveCandidate(`/documents/${job.id}/confirm-new-candidate`, { method: 'POST' })} /></div>
    </section>
  </div>;

  const workflowStep = job?.candidate_id ? 3 : job?.profile ? 2 : file ? 1 : 0;

  return <CandidateShell>
      <dialog ref={deleteDialog} className="confirm-dialog" onCancel={() => setPendingDelete(null)} onClick={event => { if (event.target === event.currentTarget) setPendingDelete(null); }}>
        {pendingDelete && <><div className="confirm-dialog-content"><h2>Delete {pendingDelete.filename}?</h2><p>The original file and extracted information will be removed from the CV library. This action cannot be undone.</p></div><div className="confirm-dialog-actions"><button className="secondary" autoFocus onClick={() => setPendingDelete(null)}>Cancel</button><button className="danger" onClick={() => deleteJob(pendingDelete)}>Delete CV</button></div></>}
      </dialog>
      {libraryMode ? job ? <section className="library-detail">
        <button className="back-link" type="button" onClick={() => openLibrary(false)}><Icon name="arrowLeft" size={15} /> CV library</button>
        <div className="page-heading"><div><h1>{job.filename}</h1><p>Review the original document and the information stored from extraction.</p></div><Status value={job.status} /></div>
        {error && <div className="error" role="alert">{error}</div>}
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
      </section> : <>
        <header className="page-header import-header"><div><h1>Import CV</h1><p>Upload one document, extract its information, then confirm which candidate it belongs to.</p></div><div className="page-actions"><span className={`api-status ${connected ? 'online' : ''}`}><i />{connected ? 'API connected' : 'API unavailable'}</span><Link className="button secondary" to="/cvs">Open CV library</Link></div></header>
        <ol className="import-steps" aria-label="CV import progress">
          <li className={workflowStep >= 0 ? 'active' : ''}><span>1</span><div><strong>Choose CV</strong><small>PDF, TXT or Markdown</small></div></li>
          <li className={workflowStep >= 1 ? 'active' : ''}><span>2</span><div><strong>Extract</strong><small>Read and structure the content</small></div></li>
          <li className={workflowStep >= 2 ? 'active' : ''}><span>3</span><div><strong>Confirm candidate</strong><small>Assign or create a profile</small></div></li>
        </ol>

        <section className="upload" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); choose(event.dataTransfer.files[0]); }}>
          <div className="upload-icon"><Icon name="upload" size={22} /></div>
          <div className="upload-copy"><strong>{file ? file.name : 'Drop a CV here'}</strong><span>{file ? `${(file.size / 1024).toFixed(0)} KB · Ready to extract` : 'PDF, TXT or Markdown · Up to 25 MB'}</span></div>
          <input ref={input} type="file" accept=".pdf,.txt,.md" hidden onChange={event => choose(event.target.files[0])} />
          <button className="secondary" disabled={!!busy} onClick={() => input.current.click()}>{file ? 'Change file' : 'Browse files'}</button>
          <button disabled={!file || !!busy} onClick={extract}>{busy ? 'Processing…' : 'Extract information'} {!busy && <Icon name="arrow" size={15} />}</button>
        </section>

        {error && <div className="error" role="alert">{error}</div>}
        {(file || job) && documentWorkspace}
      </>}
  </CandidateShell>;
}

function App() {
  return <BrowserRouter><Routes>
    <Route path="/" element={<OverviewPage />} />
    <Route path="/pipeline" element={<PipelinePage />} />
    <Route path="/candidates" element={<CandidateListPage />} />
    <Route path="/candidates/:candidateId" element={<CandidateDetailPage />} />
    <Route path="/jobs" element={<JobListPage />} />
    <Route path="/jobs/:jobId" element={<JobDetailPage />} />
    <Route path="/cvs" element={<ExtractionPage mode="library" />} />
    <Route path="/extract" element={<ExtractionPage mode="import" />} />
  </Routes></BrowserRouter>;
}

createRoot(document.getElementById('root')).render(<App />);
