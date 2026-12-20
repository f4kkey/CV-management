import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../../../shared/ui/Icon';
import { api } from '../../../shared/api/api';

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
export const duration = seconds => {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 60) return `${Number(seconds.toFixed(1))} s`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
};
const multiline = new Set(['summary', 'description']);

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

export function Status({ value }) {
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
    Promise.all(ids.map(id => api(`/candidates/${id}`)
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

export default function CvResults({ job, busy, onDownload, onSave, onAssign, onCreateCandidate }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    setEditing(false);
    setDraft(null);
    setMessage('');
  }, [job?.id]);

  const cvProfile = job?.document_profile === undefined ? job?.profile : job.document_profile;
  const shownProfile = editing ? draft : cvProfile;
  if (!job || (!cvProfile && !job.candidate_id)) {
    return <div className="empty">
      <h3>{busy ? 'Reading CV…' : job?.status === 'failed' ? 'Extraction failed' : 'No results'}</h3>
      {job?.error && <p>{job.error}</p>}
    </div>;
  }

  return <>
    <div className="result-actions">
      <div className="result-meta"><Status value={job.status} />{job.seconds != null && <span>Extraction time <strong>{duration(job.seconds)}</strong></span>}</div>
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
          {job.candidate_id && job.profile && <button className="text-button" type="button" onClick={() => { setDraft(clone(job.profile)); setEditing(true); setMessage(''); }}>Edit candidate profile</button>}
          {cvProfile && <button className="text-button" type="button" onClick={onDownload}>Export JSON <Icon name="download" size={14} /></button>}
        </>}
      </div>
    </div>
    {job.candidate_match_status === 'needs_review' && <CandidateMatches job={job} onAssign={onAssign} onCreateCandidate={onCreateCandidate} />}
    {job.candidate_id && <Link className="candidate-result-link" to={`/candidates/${job.candidate_id}`}>Open candidate profile</Link>}
    {message && <p className={message === 'Saved' ? 'save-message' : 'save-message save-error'} role="status">{message}</p>}
    {editing && <h3>Candidate profile</h3>}
    {!shownProfile && <p className="missing">No structured details saved for this CV.</p>}
    {Object.entries(shownProfile || {}).filter(([key, value]) => !hidden.has(key) && (editing || present(value))).map(([key, value]) =>
      <section className="result-section" key={key}>
        <h3>{label(key)}{Array.isArray(value) && <span className="count">{value.length}</span>}</h3>
        {editing
          ? <Editor value={draft[key]} fieldKey={key} sectionKey={key} onChange={next => setDraft(current => ({ ...current, [key]: next }))} />
          : present(value) ? <Fields value={value} /> : <p className="missing">Not provided / not extracted</p>}
      </section>)}
  </>;
}
