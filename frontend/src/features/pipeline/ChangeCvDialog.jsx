import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, jsonOptions } from '../../shared/api/api';

const processingStatuses = ['queued', 'reading', 'extracting'];

export default function ChangeCvDialog({ application, onSaved, onClose }) {
  const dialog = useRef(null);
  const [documents, setDocuments] = useState(null);
  const [current, setCurrent] = useState(application);
  const [selected, setSelected] = useState('');
  const [problem, setProblem] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    dialog.current.showModal();
    api(`/candidates/${application.candidate.id}/documents`, { signal: controller.signal })
      .then(setDocuments)
      .catch(error => { if (error.name !== 'AbortError') setProblem(error); });
    return () => controller.abort();
  }, [application.candidate.id]);

  const cvId = current.cv_document?.id ?? null;
  const alternatives = documents?.filter(document => document.id !== cvId);
  const canEdit = current.status === 'active' && ['open', 'paused'].includes(current.job.status);
  const stale = problem?.detail?.code === 'cv_changed';
  const canSave = canEdit && !!selected && !stale && alternatives?.some(
    document => document.id === selected && !processingStatuses.includes(document.extraction_status)
  );

  async function reload() {
    setBusy(true);
    setProblem(null);
    try {
      const [fresh, files] = await Promise.all([
        api(`/applications/${application.id}`),
        api(`/candidates/${application.candidate.id}/documents`),
      ]);
      setCurrent(fresh);
      setDocuments(files);
      setSelected('');
    } catch (error) {
      setProblem(error);
      setSelected('');
    } finally { setBusy(false); }
  }

  async function save(event) {
    event.preventDefault();
    if (!canSave || busy) return;
    setBusy(true);
    setProblem(null);
    try {
      const saved = await api(`/applications/${application.id}`, jsonOptions('PATCH', {
        cv_document_id: selected,
        expected_cv_document_id: cvId,
      }));
      onSaved(saved);
    } catch (error) {
      setProblem(error);
      if (error.detail?.code === 'cv_changed') setSelected('');
    } finally { setBusy(false); }
  }

  return <dialog ref={dialog} className="confirm-dialog" aria-labelledby="change-cv-title"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <form onSubmit={save}>
      <div className="confirm-dialog-content">
        <h2 id="change-cv-title">{cvId ? "Change CV" : "Add CV"}</h2>
        <p>{application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate'}</p>
        <p className="cv-choice-filename">Current CV: {current.cv_document?.filename || 'No CV selected'}</p>
        {!canEdit && <p>This application is no longer open for CV changes.</p>}
        {!documents && !problem && <p role="status">Loading candidate CVs…</p>}
        {canEdit && alternatives?.length === 0 && <p>
          <Link to={'/extract?' + new URLSearchParams(cvId
            ? { candidate: application.candidate.id }
            : { candidate: application.candidate.id, application: application.id, job: application.job.id })}>
            Import a CV for this application
          </Link>
        </p>}
        {!!alternatives?.length && <label>Replacement CV
          <select value={selected} disabled={busy || !canEdit || stale} onChange={event => setSelected(event.target.value)}>
            <option value="">Choose a CV</option>
            {alternatives.map(document => {
              const processing = processingStatuses.includes(document.extraction_status);
              return <option key={document.id} value={document.id} disabled={processing}>
                {document.filename}{processing ? ' (processing)' : ''}
              </option>;
            })}
          </select>
        </label>}
        {problem && <div className="error" role="alert">{problem.message}</div>}
      </div>
      <div className="confirm-dialog-actions">
        <button className="secondary" type="button" disabled={busy} onClick={onClose}>Cancel</button>
        {stale || (!documents && problem)
          ? <button type="button" disabled={busy} onClick={reload}>Reload application</button>
          : <button disabled={!canSave || busy}>{busy ? 'Saving…' : 'Save CV'}</button>}
      </div>
    </form>
  </dialog>;
}
