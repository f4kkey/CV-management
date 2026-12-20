import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/api/api';
import { Fields } from '../candidates/CandidateDetailPage';

export default function ApplicationInspector({ application, children }) {
  const [candidate, setCandidate] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setCandidate(null);
    setError('');
    api('/candidates/' + application.candidate.id, { signal: controller.signal })
      .then(setCandidate)
      .catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); });
    return () => controller.abort();
  }, [application.candidate.id]);
  const cv = application.cv_document;
  const sourceProfile = cv
    ? candidate?.documents?.find(document => document.id === cv.id)?.profile
    : candidate?.profile;
  const email = application.candidate.primary_email || candidate?.profile?.personal_information?.emails?.[0];
  return <aside className="application-inspector" aria-label="Application details">
    <header>
      <div><h3>{application.candidate.full_name || application.candidate.primary_email || 'Unnamed candidate'}</h3>
        <p>{application.current_stage.name}{application.status !== 'active' && ' · ' + application.status}</p>
        {email && <p>{email}</p>}
        {application.disposition_reason?.name && <p>{application.disposition_reason.name}</p>}
      </div>
    </header>
    {children}
    <div className="application-inspector-links">
      <Link to={'/candidates/' + application.candidate.id}>Open candidate profile</Link>
      {application.cv_document && <a href={'/api/documents/' + application.cv_document.id + '/original'}
        target="_blank" rel="noreferrer">Open {application.cv_document.filename}</a>}
    </div>
    {(application.source || application.applied_at) && <p className="stage-meta">
      {[application.source, application.applied_at && new Date(application.applied_at).toLocaleDateString()].filter(Boolean).join(' · ')}
    </p>}
    {error && <p className="error" role="alert">{error}</p>}
    {!candidate && !error && <p role="status">Loading profile…</p>}
    {candidate && <div className="profile-view">
      <h4>{cv ? 'Selected CV details' : 'Candidate information'}</h4>
      {sourceProfile ? <Fields value={sourceProfile} /> : <p>No structured details saved for this CV.</p>}
    </div>}
  </aside>;
}
