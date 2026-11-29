import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from './api';
import CandidateShell from './CandidateShell';
import PdfPreview from './PdfPreview';
import ProfileEditor from './ProfileEditor';
import Icon from './Icon';

const hidden = new Set(['schema_version', 'evidence', 'normalized_name', 'extraction_warnings']);
const label = value => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
const present = value => value !== null && value !== undefined && value !== '' &&
  (Array.isArray(value) ? value.some(present) : typeof value === 'object'
    ? Object.entries(value).some(([key, item]) => !hidden.has(key) && present(item))
    : value !== false);

function Fields({ value }) {
  if (Array.isArray(value)) {
    if (!value.length) return <p className="missing">Not provided</p>;
    if (value.every(item => typeof item !== 'object')) return <div className="chips">{value.map((item, index) => <span key={index}>{item}</span>)}</div>;
    if (value.every(item => item?.raw_name)) return <div className="chips">{value.map((item, index) => <span key={index}>{item.raw_name}</span>)}</div>;
    return <div className="records">{value.map((item, index) => <div className="record" key={index}><Fields value={item} /></div>)}</div>;
  }
  if (value && typeof value === 'object') return <dl>{Object.entries(value).filter(([key, item]) => !hidden.has(key) && present(item)).map(([key, item]) => <div className="field" key={key}><dt>{label(key)}</dt><dd><Fields value={item} /></dd></div>)}</dl>;
  return <span>{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value ?? 'Not provided')}</span>;
}

export default function CandidateDetailPage() {
  const { candidateId } = useParams();
  const [searchParams] = useSearchParams();
  const requestedDocumentId = searchParams.get('document');
  const navigate = useNavigate();
  const [candidate, setCandidate] = useState(null);
  const [draft, setDraft] = useState(null);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [applications, setApplications] = useState([]);
  const requestedTab = searchParams.get('tab');
  const [tab, setTab] = useState(['profile', 'applications', 'cvs'].includes(requestedTab) ? requestedTab : 'profile');
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [note, setNote] = useState('');
  const [editingNote, setEditingNote] = useState(null);
  const [tag, setTag] = useState('');
  const [error, setError] = useState('');
  const uploadInput = useRef();
  const deleteDialog = useRef();

  const load = () => api(`/candidates/${candidateId}`).then(value => {
    setCandidate(value);
    setDraft(structuredClone(value.profile));
    setSelectedDocument(current => value.documents.find(item => item.id === (current?.id || requestedDocumentId)) || value.documents[0] || null);
    return value;
  }).catch(problem => { setError(problem.message); return null; });
  const loadApplications = () => api(`/candidates/${candidateId}/applications`).then(value => setApplications(value.items)).catch(problem => setError(problem.message));
  useEffect(() => { load(); loadApplications(); }, [candidateId]);
  function selectTab(value) {
    setTab(value);
    const next = { tab: value };
    if (value === 'cvs' && selectedDocument?.id) next.document = selectedDocument.id;
    navigate({ search: new URLSearchParams(next).toString() }, { replace: true });
  }
  useEffect(() => {
    const dialog = deleteDialog.current;
    if (!dialog) return;
    if (confirmingDelete && !dialog.open) dialog.showModal();
    if (!confirmingDelete && dialog.open) dialog.close();
  }, [confirmingDelete]);

  async function mutate(path, options) {
    setError('');
    try {
      const result = await api(path, options);
      await load();
      return result;
    } catch (problem) {
      setError(problem.message);
      return null;
    }
  }

  async function saveProfile() {
    setSaving(true);
    const result = await mutate(`/candidates/${candidateId}/profile`, jsonOptions('PATCH', { profile: draft, profile_version: candidate.profile_version }));
    setSaving(false);
    if (result) setEditing(false);
  }

  async function uploadDocument(file) {
    if (!file) return;
    const body = new FormData();
    body.append('file', file);
    await mutate(`/candidates/${candidateId}/documents`, { method: 'POST', body });
  }

  async function addTag(event) {
    event.preventDefault();
    if (tag.trim() && await mutate(`/candidates/${candidateId}/tags`, jsonOptions('POST', { name: tag }))) setTag('');
  }

  async function addNote(event) {
    event.preventDefault();
    if (note.trim() && await mutate(`/candidates/${candidateId}/notes`, jsonOptions('POST', { body: note }))) setNote('');
  }

  async function saveNote(event) {
    event.preventDefault();
    if (!editingNote?.body.trim()) return;
    const result = await mutate(
      `/candidates/${candidateId}/notes/${editingNote.id}`,
      jsonOptions('PATCH', { body: editingNote.body }),
    );
    if (result) setEditingNote(null);
  }

  async function deleteCandidate() {
    setConfirmingDelete(false);
    setDeleting(true);
    setError('');
    try {
      await api(`/candidates/${candidateId}`, { method: 'DELETE' });
      navigate('/candidates');
    } catch (problem) {
      setError(problem.message);
      setDeleting(false);
    }
  }

  if (!candidate) return <CandidateShell><div className="loading-line">{error || 'Loading candidate…'}</div></CandidateShell>;
  return <CandidateShell>
    <Link className="back-link" to="/candidates"><Icon name="arrowLeft" size={15} /> Candidates</Link>
    <div className="candidate-title">
      <div className="avatar large">{(candidate.full_name || '?')[0]}</div>
      <div><h1>{candidate.full_name || 'Unnamed candidate'}</h1><p>{candidate.current_position || 'Position not provided'}{candidate.location ? ` · ${candidate.location}` : ''}</p></div>
      <div className="title-actions">
        {tab === 'profile' && <button className="secondary" onClick={() => setEditing(true)}>Edit profile</button>}
        <button className="delete-candidate" disabled={deleting} onClick={() => setConfirmingDelete(true)}>{deleting ? 'Deleting…' : 'Delete candidate'}</button>
      </div>
    </div>
    <div className="candidate-contact-summary" aria-label="Candidate summary">
      <span><small>Email</small>{candidate.primary_email ? <a href={`mailto:${candidate.primary_email}`}>{candidate.primary_email}</a> : <strong>Not provided</strong>}</span>
      <span><small>Phone</small>{candidate.primary_phone ? <a href={`tel:${candidate.primary_phone}`}>{candidate.primary_phone}</a> : <strong>Not provided</strong>}</span>
      <span><small>Location</small><strong>{candidate.location || 'Not provided'}</strong></span>
      <span><small>Applications</small><strong>{applications.length}</strong></span>
      <span><small>CV documents</small><strong>{candidate.documents.length}</strong></span>
    </div>
    <div className="candidate-tabs" role="tablist" aria-label="Candidate details">
      <button role="tab" aria-selected={tab === 'profile'} className={tab === 'profile' ? 'active' : ''} onClick={() => selectTab('profile')}>Profile</button>
      <button role="tab" aria-selected={tab === 'applications'} className={tab === 'applications' ? 'active' : ''} onClick={() => selectTab('applications')}>Applications <b>{applications.length}</b></button>
      <button role="tab" aria-selected={tab === 'cvs'} className={tab === 'cvs' ? 'active' : ''} onClick={() => selectTab('cvs')}>CVs <b>{candidate.documents.length}</b></button>
    </div>
    {error && <div className="error" role="alert">{error}{error.includes('changed after you opened') && <button className="secondary" onClick={() => { setError(''); load(); }}>Reload</button>}</div>}
    <dialog ref={deleteDialog} className="confirm-dialog" aria-labelledby="delete-candidate-title" aria-describedby="delete-candidate-description" onCancel={() => setConfirmingDelete(false)} onClick={event => { if (event.target === event.currentTarget) setConfirmingDelete(false); }}>
      <div className="confirm-dialog-content">
        <h2 id="delete-candidate-title">Delete {candidate.full_name || 'this candidate'}?</h2>
        <p id="delete-candidate-description">The candidate profile, notes and tags will be removed. Their CV files will stay in the CV library.</p>
        {!!applications.length && <p className="confirm-dialog-warning">This candidate still has {applications.length} job application{applications.length === 1 ? '' : 's'}. Remove those applications before deleting the candidate.</p>}
      </div>
      <div className="confirm-dialog-actions">
        <button className="secondary" type="button" autoFocus onClick={() => setConfirmingDelete(false)}>Cancel</button>
        <button className="danger" type="button" disabled={deleting || !!applications.length} onClick={deleteCandidate}>{deleting ? 'Deleting…' : 'Delete candidate'}</button>
      </div>
    </dialog>

    {tab === 'profile' && <div className="candidate-layout">
      <div>
        <section className="detail-card"><div className="card-heading"><h2>Profile</h2></div>{editing ? <ProfileEditor profile={draft} onChange={setDraft} onSave={saveProfile} saving={saving} onCancel={() => { setDraft(structuredClone(candidate.profile)); setEditing(false); }} /> : <div className="profile-view"><Fields value={candidate.profile} /></div>}</section>
      </div>
      <aside className="candidate-side">
        <section className="detail-card"><div className="card-heading"><h2>Tags</h2></div><div className="tag-stack editable">{candidate.tags.map(item => <button title={`Remove ${item.name}`} key={item.id} onClick={() => mutate(`/candidates/${candidateId}/tags/${item.id}`, { method: 'DELETE' })}>{item.name}<Icon name="close" size={12} /></button>)}</div><form className="inline-form" onSubmit={addTag}><input aria-label="New tag" value={tag} onChange={event => setTag(event.target.value)} placeholder="Add tag" /><button>Add</button></form></section>
        <section className="detail-card"><div className="card-heading"><h2>Notes</h2></div><form onSubmit={addNote}><textarea className="note-input" value={note} onChange={event => setNote(event.target.value)} placeholder="Add note" /><button>Add note</button></form><div className="notes">{candidate.notes.map(item => <article key={item.id}>{editingNote?.id === item.id ? <form className="note-editor" onSubmit={saveNote}><textarea autoFocus value={editingNote.body} onChange={event => setEditingNote({ ...editingNote, body: event.target.value })} /><div><button className="secondary" type="button" onClick={() => setEditingNote(null)}>Cancel</button><button disabled={!editingNote.body.trim()}>Save</button></div></form> : <><p>{item.body}</p><small>{new Date(item.created_at).toLocaleString()}</small><button className="text-button note-edit" onClick={() => setEditingNote({ id: item.id, body: item.body })}>Edit</button><button className="danger-text" onClick={() => mutate(`/candidates/${candidateId}/notes/${item.id}`, { method: 'DELETE' })}>Delete</button></>}</article>)}</div></section>
      </aside>
    </div>}
    {tab === 'applications' && <section className="detail-card candidate-applications-panel">
      <div className="card-heading"><div><h2>Job applications</h2><p>Hiring progress is tracked separately for each job and selected CV.</p></div><span>{applications.length}</span></div>
      <div className="candidate-application-list">
        {applications.map(application => <Link to={`/pipeline?job=${application.job.id}`} key={application.id}>
          <span className="application-job"><strong>{application.job.title}</strong><small>{application.cv_document?.filename || 'CV unavailable'} · {application.source || 'Source not set'}</small></span>
          <span><small>Current stage</small><strong>{application.current_stage.name}</strong></span>
          <span><small>Status</small><strong className={`application-status ${application.status}`}>{application.status}</strong></span>
          <span><small>Applied</small><strong>{new Date(application.applied_at).toLocaleDateString()}</strong></span>
          <span><small>Last movement</small><strong>{new Date(application.stage_changed_at).toLocaleDateString()}</strong></span>
        </Link>)}
        {!applications.length && <div className="page-empty"><h2>No job applications</h2><p>Add this candidate from the pipeline of an open job.</p><Link className="button" to="/jobs">Browse jobs</Link></div>}
      </div>
    </section>}
    {tab === 'cvs' && <section className="detail-card candidate-cvs">
      <div className="card-heading"><h2>CVs</h2><button onClick={() => uploadInput.current.click()}>Add CV</button><input ref={uploadInput} hidden type="file" accept=".pdf,.txt,.md" onChange={event => uploadDocument(event.target.files[0])} /></div>
      <div className="document-list">{candidate.documents.map(document => <button className={selectedDocument?.id === document.id ? 'selected' : ''} key={document.id} onClick={() => setSelectedDocument(document)}><span><strong>{document.filename}</strong><small>{document.extraction_status || 'Stored'} · {document.extraction_seconds ? `${document.extraction_seconds}s` : '-'}</small></span><i>{document.candidate_match_status.replace('_', ' ')}</i></button>)}{!candidate.documents.length && <p className="missing">No CVs.</p>}</div>
      {selectedDocument && <div className="candidate-document-preview">{selectedDocument.content_type === 'application/pdf' ? <PdfPreview source={selectedDocument.source_url} /> : <iframe title={selectedDocument.filename} src={selectedDocument.source_url} />}</div>}
      {selectedDocument?.profile && <details className="extracted-profile"><summary>Extracted information</summary><div className="profile-view"><Fields value={selectedDocument.profile} /></div></details>}
      {selectedDocument?.profile && <button className="secondary adopt-button" onClick={() => mutate(`/candidates/${candidateId}/documents/${selectedDocument.id}/adopt-profile`, { method: 'POST' })}>Use as profile</button>}
    </section>}
  </CandidateShell>;
}
