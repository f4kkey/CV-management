import React, { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, jsonOptions } from './api';
import CandidateShell from './CandidateShell';
import PdfPreview from './PdfPreview';
import ProfileEditor from './ProfileEditor';

const hidden = new Set(['schema_version', 'evidence', 'normalized_name', 'extraction_warnings']);
const label = value => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());
const present = value => value !== null && value !== undefined && value !== '' && (Array.isArray(value) ? value.some(present) : typeof value === 'object' ? Object.entries(value).some(([key, item]) => !hidden.has(key) && present(item)) : value !== false);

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
  const [candidate, setCandidate] = useState(null);
  const [draft, setDraft] = useState(null);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [revisions, setRevisions] = useState([]);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState('');
  const [tag, setTag] = useState('');
  const [error, setError] = useState('');
  const uploadInput = useRef();

  const load = () => api(`/candidates/${candidateId}`).then(value => {
    setCandidate(value);
    setDraft(structuredClone(value.profile));
    setSelectedDocument(current => value.documents.find(item => item.id === current?.id) || value.documents[0] || null);
    return value;
  }).catch(problem => { setError(problem.message); return null; });
  const loadRevisions = () => api(`/candidates/${candidateId}/revisions`).then(setRevisions).catch(problem => setError(problem.message));
  useEffect(() => { load(); loadRevisions(); }, [candidateId]);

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
    if (result) { setEditing(false); await loadRevisions(); }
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

  if (!candidate) return <CandidateShell><div className="loading-line">{error || 'Loading candidate...'}</div></CandidateShell>;
  return <CandidateShell>
    <Link className="back-link" to="/candidates">Back to candidates</Link>
    <div className="candidate-title">
      <div className="avatar large">{(candidate.full_name || '?')[0]}</div>
      <div><span className="eyebrow">CANDIDATE PROFILE - VERSION {candidate.profile_version}</span><h1>{candidate.full_name || 'Unnamed candidate'}</h1><p>{candidate.current_position || 'Position not provided'}{candidate.location ? ` - ${candidate.location}` : ''}</p></div>
      <div className="title-actions"><button className="secondary" onClick={() => setEditing(true)}>Edit profile</button><button className={candidate.archived_at ? '' : 'danger'} onClick={() => mutate(`/candidates/${candidateId}/${candidate.archived_at ? 'restore' : 'archive'}`, { method: 'POST' })}>{candidate.archived_at ? 'Restore' : 'Archive'}</button></div>
    </div>
    {candidate.archived_at && <div className="archive-banner">This candidate is archived. Their profile and documents remain available.</div>}
    {error && <div className="error" role="alert">{error}{error.includes('changed after you opened') && <button className="secondary" onClick={() => { setError(''); load(); }}>Reload current profile</button>}</div>}
    <div className="candidate-layout">
      <div>
        <section className="detail-card"><div className="card-heading"><h2>Profile</h2><span>Recruiter-approved record</span></div>{editing ? <ProfileEditor profile={draft} onChange={setDraft} onSave={saveProfile} saving={saving} onCancel={() => { setDraft(structuredClone(candidate.profile)); setEditing(false); }} /> : <div className="profile-view"><Fields value={candidate.profile} /></div>}</section>
        <section className="detail-card">
          <div className="card-heading"><h2>CV documents</h2><button onClick={() => uploadInput.current.click()}>Add CV</button><input ref={uploadInput} hidden type="file" accept=".pdf,.txt,.md" onChange={event => uploadDocument(event.target.files[0])} /></div>
          <div className="document-list">{candidate.documents.map(document => <button className={selectedDocument?.id === document.id ? 'selected' : ''} key={document.id} onClick={() => setSelectedDocument(document)}><span><strong>{document.filename}</strong><small>{document.extraction_status || 'Stored'} - {document.extraction_seconds ? `${document.extraction_seconds}s` : '-'}</small></span><i>{document.candidate_match_status.replace('_', ' ')}</i></button>)}</div>
          {selectedDocument && <div className="candidate-document-preview">{selectedDocument.content_type === 'application/pdf' ? <PdfPreview source={selectedDocument.source_url} /> : <iframe title={selectedDocument.filename} src={selectedDocument.source_url} />}</div>}
          {selectedDocument?.profile && <details className="extracted-profile"><summary>View this document's original extraction</summary><div className="profile-view"><Fields value={selectedDocument.profile} /></div></details>}
          {selectedDocument?.profile && <button className="secondary adopt-button" onClick={() => mutate(`/candidates/${candidateId}/documents/${selectedDocument.id}/adopt-profile`, { method: 'POST' }).then(loadRevisions)}>Use this CV as candidate profile</button>}
        </section>
      </div>
      <aside className="candidate-side">
        <section className="detail-card"><div className="card-heading"><h2>Tags</h2></div><div className="tag-stack editable">{candidate.tags.map(item => <button title="Remove tag" key={item.id} onClick={() => mutate(`/candidates/${candidateId}/tags/${item.id}`, { method: 'DELETE' })}>{item.name} x</button>)}</div><form className="inline-form" onSubmit={addTag}><input aria-label="New tag" value={tag} onChange={event => setTag(event.target.value)} placeholder="Add tag" /><button>Add</button></form></section>
        <section className="detail-card"><div className="card-heading"><h2>Notes</h2></div><form onSubmit={addNote}><textarea className="note-input" value={note} onChange={event => setNote(event.target.value)} placeholder="Add a recruiter note..." /><button>Add note</button></form><div className="notes">{candidate.notes.map(item => <article key={item.id}><p>{item.body}</p><small>{new Date(item.created_at).toLocaleString()}</small><button className="danger-text" onClick={() => mutate(`/candidates/${candidateId}/notes/${item.id}`, { method: 'DELETE' })}>Delete</button><button className="text-button note-edit" onClick={() => { const body = window.prompt('Edit note', item.body); if (body !== null) mutate(`/candidates/${candidateId}/notes/${item.id}`, jsonOptions('PATCH', { body })); }}>Edit</button></article>)}</div></section>
        <section className="detail-card"><div className="card-heading"><h2>Profile history</h2></div><div className="revision-list">{revisions.map(revision => <div key={revision.id}><strong>Version {revision.version}</strong><span>{revision.source.replaceAll('_', ' ')}</span><small>{new Date(revision.created_at).toLocaleString()}</small></div>)}</div></section>
      </aside>
    </div>
  </CandidateShell>;
}
