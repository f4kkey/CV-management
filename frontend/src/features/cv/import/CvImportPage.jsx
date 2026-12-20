import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { api, jsonOptions } from '../../../shared/api/api';
import { useApiRead } from '../../../shared/api/useApiRead';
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

function CandidateLinkField({ choice, onChoose, disabled }) {
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 200);
    return () => clearTimeout(timer);
  }, [query]);
  const result = useApiRead(search === query && query.trim() && !choice
    ? '/candidates?' + new URLSearchParams({ q: query.trim(), page_size: '8' }) : null);

  return <section className="import-candidate-link" aria-label="Candidate link">
    {choice ? <div><strong>Link to candidate</strong><span>{choice.full_name || choice.primary_email || 'Unnamed candidate'}</span>
      <button className="text-button" disabled={disabled} onClick={() => { setQuery(''); onChoose(null); }}>Clear</button>
    </div> : <details>
      <summary>Link to an existing candidate</summary>
      <label>Find candidate<input placeholder="Search name or email" value={query} disabled={disabled}
        onChange={event => setQuery(event.target.value)} /></label>
      {query.trim() && !result && <p role="status">Searching…</p>}
      {result?.error && <p className="error" role="alert">{result.error.message}</p>}
      {result?.data?.items.length === 0 && <p>No matching candidates.</p>}
      {!!result?.data?.items.length && <ul className="stage-people">
        {result.data.items.map(person => <li key={person.id}><button disabled={disabled}
          onClick={() => onChoose(person)}>{person.full_name || person.primary_email || 'Unnamed candidate'}
          {person.full_name && person.primary_email && <small>{person.primary_email}</small>}</button></li>)}
      </ul>}
    </details>}
  </section>;
}

function ImportWorkspace({ candidateId, jobId, applicationId }) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const input = useRef();
  const request = useRef(null);
  const [file, setFile] = useState(null);
  const [replacement, setReplacement] = useState(null);
  const [profile, setProfile] = useState({});
  const [candidate, setCandidate] = useState(null);
  const [candidateChoice, setCandidateChoice] = useState(null);
  const [savedCv, setSavedCv] = useState(null);
  const [jobTitle, setJobTitle] = useState('');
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

  useEffect(() => {
    if (!jobId) return;
    const controller = new AbortController();
    api('/jobs/' + encodeURIComponent(jobId), { signal: controller.signal })
      .then(job => setJobTitle(job.title))
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [jobId]);

  function useFile(selected) {
    setFile(selected);
    setReplacement(null);
    setProfile({});
    setSavedCv(null);
    setMessage('');
    setError('');
  }

  function choose(selected) {
    if (!selected || operation || savedCv) return;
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
      const linkedCandidateId = candidateId || candidateChoice?.id;
      if (linkedCandidateId) form.append('candidate_id', linkedCandidateId);
    }
    try {
      if (saving && applicationId) {
        const application = await api('/applications/' + encodeURIComponent(applicationId), { signal: controller.signal });
        if (application.job.id !== jobId || application.candidate.id !== candidateId) {
          throw new Error('The CV and application are for different records.');
        }
        if (application.cv_document && application.cv_document.id !== savedCv?.document_id) {
          throw new Error('This application already has a CV. Open the pipeline to choose which one to use.');
        }
      }
      const result = saving && savedCv ? savedCv : await api('/extractions/' + action, {
        method: 'POST', body: form, signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (saving) {
        if (applicationId && candidateId && jobId) {
          setSavedCv(result);
          const application = await api('/applications/' + encodeURIComponent(applicationId), { signal: controller.signal });
          if (application.job.id !== jobId || application.candidate.id !== candidateId) {
            throw new Error('The saved CV and application are for different records.');
          }
          if (application.cv_document && application.cv_document.id !== result.document_id) {
            throw new Error('This application already has a CV. Open the pipeline to choose which one to use.');
          }
          if (!application.cv_document) {
            await api('/applications/' + encodeURIComponent(applicationId), {
              ...jsonOptions('PATCH', { cv_document_id: result.document_id, expected_cv_document_id: null }),
              signal: controller.signal,
            });
          }
          navigate('/pipeline?' + new URLSearchParams({ job: jobId, application: applicationId }), { replace: true });
          return;
        }
        if (jobId) {
          const next = result.candidate_id
            ? '/jobs/' + encodeURIComponent(jobId) + '/candidates/add?' + new URLSearchParams({ candidate: result.candidate_id, cv: result.document_id })
            : '/cvs?' + new URLSearchParams({ cv: result.id, job: jobId });
          navigate(next, { replace: true });
          return;
        }
        const destination = candidateId
          ? candidateBack + '&document=' + encodeURIComponent(result.document_id || result.id)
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
  const candidateParams = new URLSearchParams(state?.candidateFilters);
  candidateParams.set('tab', 'cvs');
  candidateParams.delete('document');
  const candidateBack = '/candidates/' + encodeURIComponent(candidateId) + '?' + candidateParams;
  const back = jobId ? '/pipeline?' + new URLSearchParams({ job: jobId, application: applicationId || '' })
    : candidateId ? candidateBack : '/cvs';
  return <CandidateShell>
    <div className="cv-import">
      <header className="page-header">
        <div>
          <h1>{file ? 'Review CV' : 'Import CV'}</h1>
          {file && <p className="import-file-name">{file.name}</p>}
          {jobTitle && <p>Job: <strong>{jobTitle}</strong></p>}
          {candidate && <p>Adding a CV for <strong>{title}</strong></p>}
        </div>
        <div className="page-actions">
          <Link className="button secondary" to={back}>{jobId ? 'Back to pipeline' : candidateId ? 'Back to candidate' : 'CV library'}</Link>
          {file && <>
            <button className="secondary" type="button" disabled={!!operation || !!replacement || !!savedCv}
              onClick={() => input.current.click()}>Change file</button>
            <button type="submit" form={profileForm} disabled={!!operation || !!replacement || !!candidateUnavailable}>
              {operation === 'import' ? 'Saving CV…' : jobId ? 'Save and continue' : 'Save CV'}
            </button>
          </>}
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

      {!file ? <section className="import-dropzone import-start" onDragOver={event => event.preventDefault()}
        onDrop={event => { event.preventDefault(); choose(event.dataTransfer.files[0]); }}>
        <Icon name="upload" size={25} />
        <h2>Choose a CV</h2>
        <p>Drop a PDF, TXT or Markdown file here. Up to 25 MB.</p>
        <button type="button" onClick={() => input.current.click()}>Browse files</button>
      </section> : <div className="workspace import-workspace">
        <section className="panel import-original" aria-labelledby="import-original-title">
          <header className="panel-heading"><h2 id="import-original-title">Original CV</h2></header>
          <div className="document" onDragOver={event => event.preventDefault()} onDrop={event => {
            event.preventDefault();
            if (!replacement) choose(event.dataTransfer.files[0]);
          }}>
            {file.name.toLowerCase().endsWith('.pdf') ? <PdfPreview source={file} /> : <TextCvPreview source={file} />}
          </div>
        </section>
        <section className="panel import-details" aria-labelledby="import-details-title">
          <header className="panel-heading">
            <h2 id="import-details-title">Review details</h2>
            <button type="button" className="secondary compact" disabled={!!operation || !!replacement || !!savedCv} onClick={() => send('preview')}>
              {operation === 'preview' ? 'Extracting…' : 'Extract with AI'}
            </button>
          </header>
          <div className="import-form-scroll">
            {(message || operation === 'preview') && <p role="status" className="import-feedback">{message || 'AI is reading the CV. You can keep editing.'}</p>}
            <ProfileEditor profile={profile} onChange={setProfile} onSave={() => send('import')}
              saving={operation === 'import'} formId={profileForm} compact />
            {!candidateId && <CandidateLinkField choice={candidateChoice} onChoose={setCandidateChoice}
              disabled={!!operation || !!savedCv} />}
          </div>
        </section>
      </div>}
    </div>
  </CandidateShell>;
}

export default function CvImportPage() {
  const [params] = useSearchParams();
  const candidateId = params.get('candidate');
  const jobId = params.get('job');
  const applicationId = params.get('application');
  return <ImportWorkspace key={[candidateId, jobId, applicationId].join(':')} candidateId={candidateId} jobId={jobId} applicationId={applicationId} />;
}
