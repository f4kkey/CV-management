import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/api/api';

const processing = new Set(['queued', 'reading', 'extracting']);
export const candidateName = person => person.full_name || person.primary_email || 'Unnamed candidate';

export default function AddApplicationForm({ jobId, candidateId, cvId, busy, onAdd, onOpenExisting, onClose }) {
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState(null);
  const [selected, setSelected] = useState(candidateId || '');
  const [selection, setSelection] = useState(null);
  const [documentId, setDocumentId] = useState('');
  const [problem, setProblem] = useState(null);

  useEffect(() => {
    if (selected || !query.trim()) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      const params = new URLSearchParams({ q: query.trim(), archived: 'false', page_size: '10' });
      try {
        const result = await api('/candidates?' + params, { signal: controller.signal });
        if (!controller.signal.aborted) setSearch({ query, items: result.items });
      } catch (error) {
        if (!controller.signal.aborted) setSearch({ query, error: error.message });
      }
    }, 180);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, selected]);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    const path = '/candidates/' + encodeURIComponent(selected);
    const options = { signal: controller.signal };
    Promise.all([api(path, options), api(path + '/applications?' + new URLSearchParams({ job_id: jobId }), options)])
      .then(([person, result]) => {
        if (controller.signal.aborted) return;
        const documents = (person.documents || []).filter(doc => !processing.has(doc.extraction_status));
        setSelection({ person, documents, existing: result.items.find(item => item.job.id === jobId) });
        const preferred = documents.find(doc => doc.id === cvId);
        setDocumentId(preferred?.id || (documents.length === 1 ? documents[0].id : ''));
      })
      .catch(error => { if (!controller.signal.aborted) setProblem(error); });
    return () => controller.abort();
  }, [selected, cvId, jobId]);

  const current = selection?.person.id === selected ? selection : null;
  const existingId = current?.existing?.id || problem?.detail?.application_id;
  const canSubmit = current && !current.person.archived_at && !existingId && !busy;

  async function submit(event) {
    event.preventDefault();
    if (!canSubmit) return;
    setProblem(null);
    try {
      await onAdd({ candidate_id: selected, cv_document_id: documentId || null });
    } catch (error) {
      setProblem(error);
    }
  }

  return <form className="stage-intake" onSubmit={submit}>
    {current ? <div className="stage-intake-person">
      <strong>{candidateName(current.person)}</strong>
      <button type="button" className="text-button" disabled={busy} onClick={() => {
        setSelected(''); setSelection(null); setQuery(''); setSearch(null); setProblem(null);
      }}>Choose another candidate</button>
    </div> : <label>Find candidate
      <input value={query} disabled={!!selected || busy} onChange={event => { setQuery(event.target.value); setSearch(null); }}
        placeholder="Search name or email" />
    </label>}
    {selected && !current && !problem && <p role="status">Loading candidate…</p>}
    {!selected && query.trim() && (search?.query !== query ? <p role="status">Searching…</p>
      : search.error ? <p className="error" role="alert">{search.error}</p>
      : search.items.length ? <ul className="stage-people">{search.items.map(person => <li key={person.id}>
        <button type="button" onClick={() => setSelected(person.id)}>{candidateName(person)}{person.full_name && person.primary_email && <small>{person.primary_email}</small>}</button>
      </li>)}</ul> : <p>No matching candidates. <Link to={'/extract?' + new URLSearchParams({ job: jobId })}>Import a CV</Link></p>)}
    {current?.person.archived_at && <p role="alert">This candidate is archived.</p>}
    {existingId && <p>This candidate already has an application for this job. <button type="button" className="text-button"
      onClick={() => onOpenExisting(existingId)}>Open existing application</button></p>}
    {current && !existingId && (current.documents.length > 1
      ? <label>CV document<select value={documentId} disabled={busy} onChange={event => setDocumentId(event.target.value)}>
          <option value="">Add CV later</option>
          {current.documents.map(doc => <option key={doc.id} value={doc.id}>{doc.filename}</option>)}
        </select></label>
      : <p>{current.documents[0]?.filename || 'No CV available. You can attach one later.'}</p>)}
    {problem && !existingId && <p className="error" role="alert">{problem.message}</p>}
    <div className="stage-actions">
      <button className="secondary" type="button" onClick={onClose} disabled={busy}>Cancel</button>
      <button disabled={!canSubmit}>{busy ? 'Adding…' : 'Add to job'}</button>
    </div>
  </form>;
}
