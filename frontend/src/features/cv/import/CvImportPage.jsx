import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../../../shared/api/api';
import CandidateShell from '../../../app/layout/CandidateShell';
import Icon from '../../../shared/ui/Icon';
import PdfPreview from '../preview/PdfPreview';
import ProfileEditor from '../ProfileEditor';
import TextCvPreview from '../preview/TextCvPreview';

const profileForm = 'import-cv-profile';
const recordFields = ['work_experience', 'education', 'projects', 'certifications'];
const metadata = new Set(['evidence', 'normalized_name', 'schema_version', 'extraction_warnings']);

function hasValue(value) {
  if (Array.isArray(value)) return value.some(hasValue);
  if (value && typeof value === 'object') {
    return Object.entries(value).some(([key, item]) => !metadata.has(key) && hasValue(item));
  }
  return typeof value === 'string' ? Boolean(value.trim()) : Boolean(value);
}

function withSuggestions(draft, suggestions) {
  const result = { ...draft };
  for (const [key, value] of Object.entries(suggestions)) {
    if (metadata.has(key) || !hasValue(value)) continue;
    if (key === 'personal_information') {
      result[key] = withSuggestions(result[key] || {}, value);
    } else if (!hasValue(result[key])) {
      result[key] = value;
    }
  }
  return result;
}

function ImportWorkspace({ candidateId }) {
  const navigate = useNavigate();
  const input = useRef();
  const request = useRef(null);
  const [file, setFile] = useState(null);
  const [replacement, setReplacement] = useState(null);
  const [profile, setProfile] = useState({});
  const [candidate, setCandidate] = useState(null);
  const [candidateError, setCandidateError] = useState('');
  const [operation, setOperation] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (!candidateId) return;
    const controller = new AbortController();
    api('/candidates/' + encodeURIComponent(candidateId), { signal: controller.signal })
      .then(setCandidate)
      .catch(problem => {
        if (!controller.signal.aborted) setCandidateError(problem.message);
      });
    return () => controller.abort();
  }, [candidateId]);

  function useFile(selected) {
    setFile(selected);
    setReplacement(null);
    setProfile({});
    setMessage('');
    setError('');
  }

  function choose(selected) {
    if (!selected || operation) return;
    if (!/\.(pdf|txt|md)$/i.test(selected.name)) return setError('Choose a PDF, TXT or Markdown file.');
    if (!selected.size || selected.size > 25 * 1024 * 1024) {
      return setError('Choose a non-empty file up to 25 MB.');
    }
    if (file && hasValue(profile)) {
      setReplacement(selected);
      setError('');
    } else {
      useFile(selected);
    }
  }

  async function send(action) {
    if (!file || request.current || replacement || (action === 'import' && candidateUnavailable)) return;
    const controller = new AbortController();
    request.current = controller;
    const saving = action === 'import';
    setOperation(action);
    setError('');
    setMessage('');
    const form = new FormData();
    form.append('file', file);
    if (saving) {
      const submission = { ...profile };
      for (const field of recordFields) {
        if (submission[field]) submission[field] = submission[field].filter(hasValue);
      }
      form.append('profile', JSON.stringify(submission));
      if (candidateId) form.append('candidate_id', candidateId);
    }
    try {
      const result = await api('/extractions/' + action, {
        method: 'POST', body: form, signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (saving) {
        const destination = candidateId
          ? '/candidates/' + encodeURIComponent(candidateId) + '?tab=cvs&document=' + encodeURIComponent(result.id)
          : '/cvs?cv=' + encodeURIComponent(result.id);
        navigate(destination, { replace: true });
      } else {
        setProfile(current => withSuggestions(current, result));
        setMessage(hasValue(result) ? 'AI suggestions are ready to review.' : 'AI found no details to fill. You can enter them manually.');
      }
    } catch (problem) {
      if (!controller.signal.aborted) setError(problem.message);
    } finally {
      if (request.current === controller) request.current = null;
      if (!controller.signal.aborted) setOperation('');
    }
  }

  const candidateUnavailable = candidateId && (!candidate || candidate.archived_at);
  const title = candidate?.full_name || 'Unnamed candidate';
  const back = candidateId ? '/candidates/' + encodeURIComponent(candidateId) + '?tab=cvs' : '/cvs';
  return <CandidateShell>
    <div className="cv-import">
      <header className="page-header">
        <div>
          <h1>Import CV</h1>
          {candidate && <p>Adding a CV for <strong>{title}</strong></p>}
        </div>
        <div className="page-actions">
          <Link className="button secondary" to={back}>{candidateId ? 'Back to candidate' : 'CV library'}</Link>
          <button type="submit" form={profileForm} className={file ? "import-save-ready" : undefined} disabled={!file || !!operation || !!replacement || !!candidateUnavailable}>
            {operation === 'import' ? 'Saving CV…' : 'Save to library'}
          </button>
        </div>
      </header>

      <input ref={input} type="file" accept=".pdf,.txt,.md" hidden onChange={event => {
        choose(event.target.files[0]);
        event.target.value = '';
      }} />
      {candidateError && <p className="error" role="alert">{candidateError}</p>}
      {candidate?.archived_at && <p className="error" role="alert">Choose an active candidate before saving a CV.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {replacement && <div className="import-replace">
        <p>Replace the current CV and discard its unsaved details?</p>
        <button type="button" className="secondary" onClick={() => setReplacement(null)}>Keep current CV</button>
        <button type="button" onClick={() => useFile(replacement)}>Replace CV</button>
      </div>}

      <div className="workspace import-workspace">
        <section className="panel import-original" aria-labelledby="import-original-title">
          <header className="panel-heading">
            <div className="import-file-heading">
              <h2 id="import-original-title">Original document</h2>
              {file && <small title={file.name}>{file.name}</small>}
            </div>
            {file && <button className="text-button" type="button" disabled={!!operation || !!replacement} onClick={() => input.current.click()}>Change file</button>}
          </header>
          <div className="document" onDragOver={event => event.preventDefault()} onDrop={event => {
            event.preventDefault();
            if (!replacement) choose(event.dataTransfer.files[0]);
          }}>
            {file ? (
              file.name.toLowerCase().endsWith('.pdf') ? <PdfPreview source={file} /> : <TextCvPreview source={file} />
            ) : <div className="import-dropzone">
              <Icon name="upload" size={25} />
              <h3>Choose a CV to preview</h3>
              <p>Drop a PDF, TXT or Markdown file here. Up to 25 MB.</p>
              <button type="button" className="secondary" onClick={() => input.current.click()}>Browse files</button>
            </div>}
          </div>
        </section>
        <section className="panel import-details" aria-labelledby="import-details-title">
          <header className="panel-heading">
            <h2 id="import-details-title">CV details</h2>
            <button type="button" className="secondary compact" disabled={!file || !!operation || !!replacement} onClick={() => send('preview')}>
              {operation === 'preview' ? 'Extracting…' : 'Extract with AI'}
            </button>
          </header>
          <div className="import-form-scroll">
            {file ? <>
              <p className="import-note">Enter the details yourself, or use AI to fill empty fields.</p>
              {(message || operation === 'preview') && <p role="status" className="import-feedback">{message || 'AI is reading the CV. You can keep editing.'}</p>}
              <ProfileEditor profile={profile} onChange={setProfile} onSave={() => send('import')}
                saving={operation === 'import'} formId={profileForm} compact />
            </> : <p className="import-note">Select a file to start filling in its details.</p>}
          </div>
        </section>
      </div>
    </div>
  </CandidateShell>;
}

export default function CvImportPage() {
  const [params] = useSearchParams();
  const candidateId = params.get('candidate');
  return <ImportWorkspace key={candidateId || 'new'} candidateId={candidateId} />;
}
