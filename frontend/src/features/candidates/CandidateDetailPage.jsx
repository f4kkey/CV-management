import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';
import { useApiRead } from '../../shared/api/useApiRead';
import CandidateShell from '../../app/layout/CandidateShell';
import PdfPreview from '../cv/preview/PdfPreview';
import TextCvPreview from '../cv/preview/TextCvPreview';
import ProfileEditor from '../cv/ProfileEditor';
import { Fields, hidden, present } from '../cv/ProfileFields';
import Icon from '../../shared/ui/Icon';
import ProfileHistory, { auditAuthor } from './ProfileHistory';

const label = value => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase());

export function CandidateProfileView({ profile, candidate }) {
  const { personal_information: personal, ...sections } = profile || {};
  const extraContacts = { ...personal };
  delete extraContacts.full_name;
  if (candidate.location) delete extraContacts.location;
  if (candidate.primary_email) extraContacts.emails = (personal?.emails || [])
    .filter(email => email.toLowerCase() !== candidate.primary_email.toLowerCase());
  if (candidate.primary_phone) extraContacts.phones = (personal?.phones || [])
    .filter(phone => phone !== candidate.primary_phone);
  const fields = { personal_information: extraContacts, ...sections };
  return <div className="profile-view profile-sections">
    {Object.entries(fields).filter(([key, value]) => !hidden.has(key) && present(value)).map(([key, value]) =>
      <section key={key}><h4>{label(key)}</h4><Fields value={value} /></section>)}
    {!present(fields) && <p>No additional profile details.</p>}
  </div>;
}

export default function CandidateDetailPage() {
  const { candidateId } = useParams();
  const [params] = useSearchParams();
  const list = new URLSearchParams(params);
  for (const key of ['directory', 'tab', 'document', 'applicationsPage']) list.delete(key);
  const back = '/candidates' + (list.size ? '?' + list : '');
  return <CandidateShell><CandidateWorkspace key={candidateId} candidateId={candidateId} back={back} /></CandidateShell>;
}

export function CandidateWorkspace({ candidateId, back }) {
  const [searchParams] = useSearchParams();
  const requestedDocumentId = searchParams.get('document');
  const navigate = useNavigate();
  const [candidate, setCandidate] = useState(null);
  const [draft, setDraft] = useState(null);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const applicationsPage = Math.max(1, Number.parseInt(searchParams.get('applicationsPage'), 10) || 1);
  const applicationsPath = '/candidates/' + encodeURIComponent(candidateId) + '/applications'
    + (applicationsPage > 1 ? '?page=' + applicationsPage : '');
  const applicationResult = useApiRead(applicationsPath);
  const applications = applicationResult?.data?.items || [];
  const applicationTotal = applicationResult?.data?.total ?? applications.length;
  const requestedTab = searchParams.get('tab');
  const tab = ['profile', 'applications', 'cvs'].includes(requestedTab) ? requestedTab : 'profile';
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [note, setNote] = useState('');
  const [editingNote, setEditingNote] = useState(null);
  const [error, setError] = useState('');
  const deleteDialog = useRef();
  const scope = useRef(null);

  const load = (signal) => api(`/candidates/${candidateId}`, signal ? { signal } : undefined).then(value => {
    if (signal?.aborted) return null;
    setCandidate(value);
    setDraft(structuredClone(value.profile));
    setSelectedDocument(current => value.documents.find(item => item.id === (current?.id || requestedDocumentId)) || value.documents[0] || null);
    return value;
  }).catch(problem => {
    if (problem.name !== 'AbortError') setError(problem.message);
    return null;
  });
  useEffect(() => {
    const controller = new AbortController();
    scope.current = controller;
    setCandidate(null);
    setSelectedDocument(null);
    setEditing(false);
    setError('');
    load(controller.signal);
    return () => controller.abort();
  }, [candidateId]);
  useEffect(() => {
    if (!candidate || !requestedDocumentId) return;
    setSelectedDocument(current => candidate.documents.find(item => item.id === requestedDocumentId) || current);
  }, [candidate, requestedDocumentId]);
  function selectApplicationsPage(page) {
    const next = new URLSearchParams(searchParams);
    if (page > 1) next.set('applicationsPage', page);
    else next.delete('applicationsPage');
    navigate({ search: next.toString() }, { replace: true });
  }
  function selectTab(value) {
    const next = new URLSearchParams(searchParams);
    next.set('tab', value);
    if (value === 'cvs' && selectedDocument?.id) next.set('document', selectedDocument.id);
    else next.delete('document');
    navigate({ search: next.toString() }, { replace: true });
  }
  useEffect(() => {
    const dialog = deleteDialog.current;
    if (!dialog) return;
    if (confirmingDelete && !dialog.open) dialog.showModal();
    if (!confirmingDelete && dialog.open) dialog.close();
  }, [confirmingDelete]);

  async function mutate(path, options) {
    setError('');
    const signal = scope.current?.signal;
    try {
      const result = await api(path, { ...options, signal });
      if (signal?.aborted) return null;
      await load(signal);
      if (signal?.aborted) return null;

      return result;
    } catch (problem) {
      if (!signal?.aborted) setError(problem.message);
      return null;
    }
  }

  async function saveProfile() {
    setSaving(true);
    const result = await mutate(`/candidates/${candidateId}/profile`, jsonOptions('PATCH', { profile: draft, profile_version: candidate.profile_version }));
    setSaving(false);
    if (result) setEditing(false);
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
    const signal = scope.current?.signal;
    try {
      await api(`/candidates/${candidateId}`, { method: 'DELETE', signal });
      if (!signal?.aborted) {

        navigate(back);
      }
    } catch (problem) {
      if (!signal?.aborted) setError(problem.message);
    } finally { setDeleting(false); }
  }

  const backLink = <Link className="back-link" to={back}><Icon name="arrowLeft" size={15} />
    Back to candidates
  </Link>;
  if (!candidate) return <>{backLink}{error
    ? <div className="error" role="alert">{error}</div>
    : <div className="loading-line" role="status">Loading candidate…</div>}</>;

  return <>
    {backLink}
    <div className="candidate-title candidate-title-compact">
      <div><h1>{candidate.full_name || 'Unnamed candidate'}</h1>{(candidate.current_position || candidate.location) && <p>{[candidate.current_position, candidate.location].filter(Boolean).join(' · ')}</p>}</div>
      <div className="title-actions">
        {tab === 'profile' && <button className="secondary" onClick={() => setEditing(true)}>Edit profile</button>}
        <details className="workspace-menu"><summary aria-label="Candidate actions">⋯</summary><div>
          <button className="danger-text" disabled={deleting} onClick={() => setConfirmingDelete(true)}>{deleting ? 'Deleting…' : 'Delete candidate'}</button>
        </div></details>
      </div>
    </div>
    {(candidate.primary_email || candidate.primary_phone) && <div className="candidate-contacts">
      {candidate.primary_email && <a href={`mailto:${candidate.primary_email}`}>{candidate.primary_email}</a>}
      {candidate.primary_phone && <a href={`tel:${candidate.primary_phone}`}>{candidate.primary_phone}</a>}
    </div>}
    <div className="candidate-tabs" role="tablist" aria-label="Candidate details">
      <button role="tab" aria-selected={tab === 'profile'} className={tab === 'profile' ? 'active' : ''} onClick={() => selectTab('profile')}>Profile</button>
      <button role="tab" aria-selected={tab === 'applications'} className={tab === 'applications' ? 'active' : ''} onClick={() => selectTab('applications')}>Applications</button>
      <button role="tab" aria-selected={tab === 'cvs'} className={tab === 'cvs' ? 'active' : ''} onClick={() => selectTab('cvs')}>CVs</button>
    </div>
    {error && <div className="error" role="alert">{error}{error.includes('changed after you opened') && <button className="secondary" onClick={() => { setError(''); load(scope.current?.signal); }}>Reload</button>}</div>}
    <dialog ref={deleteDialog} className="confirm-dialog" aria-labelledby="delete-candidate-title" aria-describedby="delete-candidate-description" onCancel={() => setConfirmingDelete(false)} onClick={event => { if (event.target === event.currentTarget) setConfirmingDelete(false); }}>
      <div className="confirm-dialog-content">
        <h2 id="delete-candidate-title">Delete {candidate.full_name || 'this candidate'}?</h2>
        <p id="delete-candidate-description">The candidate profile and notes will be removed. Their CV files will stay in the CV library.</p>
        {!!applicationTotal && <p className="confirm-dialog-warning">This candidate still has {applicationTotal} job application{applicationTotal === 1 ? '' : 's'}. Remove those applications before deleting the candidate.</p>}
      </div>
      <div className="confirm-dialog-actions">
        <button className="secondary" type="button" autoFocus onClick={() => setConfirmingDelete(false)}>Cancel</button>
        <button className="danger" type="button" disabled={deleting || !!applicationTotal || !applicationResult} onClick={deleteCandidate}>{deleting ? 'Deleting…' : 'Delete candidate'}</button>
      </div>
    </dialog>

    {tab === 'profile' && <div className="candidate-layout">
      <div>
        <section className="detail-card"><div className="card-heading"><h2>Profile</h2></div>{editing ? <ProfileEditor profile={draft} onChange={setDraft} onSave={saveProfile} saving={saving} onCancel={() => { setDraft(structuredClone(candidate.profile)); setEditing(false); }} /> : <CandidateProfileView profile={candidate.profile} candidate={candidate} />}</section>
      </div>
      <aside className="candidate-side">
        <section className="detail-card"><div className="card-heading"><h2>Notes</h2></div><form onSubmit={addNote}><textarea className="note-input" value={note} onChange={event => setNote(event.target.value)} placeholder="Add note" /><button>Add note</button></form><div className="notes">{candidate.notes.map(item => <article key={item.id}>{editingNote?.id === item.id ? <form className="note-editor" onSubmit={saveNote}><textarea autoFocus value={editingNote.body} onChange={event => setEditingNote({ ...editingNote, body: event.target.value })} /><div><button className="secondary" type="button" onClick={() => setEditingNote(null)}>Cancel</button><button disabled={!editingNote.body.trim()}>Save</button></div></form> : <><p>{item.body}</p><small>{auditAuthor(item.created_by)} · {new Date(item.created_at).toLocaleString()}</small>{item.updated_by && <small>Edited by {auditAuthor(item.updated_by)}</small>}<button className="text-button note-edit" onClick={() => setEditingNote({ id: item.id, body: item.body })}>Edit</button><button className="danger-text" onClick={() => mutate(`/candidates/${candidateId}/notes/${item.id}`, { method: 'DELETE' })}>Delete</button></>}</article>)}</div></section>
        <ProfileHistory key={candidateId} candidateId={candidateId} version={candidate.profile_version} />
      </aside>
    </div>}
    {tab === 'applications' && <section className="detail-card candidate-applications-panel">
      {!applicationResult && <p role="status">Loading applications…</p>}
      {applicationResult?.error && <p className="error" role="alert">{applicationResult.error.message}</p>}
      <div className="candidate-application-list compact-applications">
        {applications.map(application => <Link to={'/pipeline?' + new URLSearchParams({
          job: application.job.id, application: application.id, stage: application.current_stage.id, status: application.status,
        })} key={application.id}>
          <span><strong>{application.job.title}</strong><small>{application.current_stage.name}
            {application.status !== 'active' && ' · ' + application.status}</small></span>
          <span>Open application</span>
        </Link>)}
        {applicationResult?.data && applicationTotal === 0 && <div className="page-empty"><h2>No job applications</h2><p>Add this candidate from the pipeline of an open job.</p><Link className="button" to="/jobs">Browse jobs</Link></div>}
      </div>
      {(applicationsPage > 1 || applicationTotal > 25) && <nav className="pagination" aria-label="Application pages">
        <button className="secondary" disabled={applicationsPage === 1}
          onClick={() => selectApplicationsPage(applicationsPage - 1)}>Previous</button>
        <span>Page {applicationsPage}</span>
        <button className="secondary" disabled={applicationsPage * 25 >= applicationTotal}
          onClick={() => selectApplicationsPage(applicationsPage + 1)}>Next</button>
      </nav>}
    </section>}
    {tab === 'cvs' && <section className="detail-card candidate-cvs">
      <div className="card-heading"><h2>CVs</h2><Link className="button" to={"/extract?candidate=" + encodeURIComponent(candidateId)} state={{ candidateFilters: searchParams.toString() }}>Add CV</Link></div>
      <div className="document-list">{candidate.documents.map(document => <button className={selectedDocument?.id === document.id ? 'selected' : ''} key={document.id} onClick={() => setSelectedDocument(document)}><span><strong>{document.filename}</strong><small>{document.extraction_status === 'failed' ? 'Extraction failed' : document.created_at && new Date(document.created_at).toLocaleDateString()}</small></span>{document.candidate_match_status === 'needs_review' && <i>Identity review</i>}</button>)}{!candidate.documents.length && <p className="missing">No CVs.</p>}</div>
      {selectedDocument && <div className="candidate-document-preview">{selectedDocument.content_type === 'application/pdf' ? <PdfPreview source={selectedDocument.source_url} /> : <TextCvPreview source={selectedDocument.source_url} />}</div>}
      {selectedDocument?.profile && <details className="extracted-profile"><summary>Extracted information</summary><div className="profile-view"><Fields value={selectedDocument.profile} /></div></details>}
      {selectedDocument?.profile && <button className="secondary adopt-button" onClick={() => mutate(`/candidates/${candidateId}/documents/${selectedDocument.id}/adopt-profile`, { method: 'POST' })}>Use as profile</button>}
    </section>}
  </>;
}
