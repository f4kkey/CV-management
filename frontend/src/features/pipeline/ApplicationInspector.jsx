import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/api/api';
import Icon from '../../shared/ui/Icon';
import { Fields } from '../candidates/CandidateDetailPage';

export default function ApplicationInspector({ application, onClose }) {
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
  return <aside className="application-inspector" aria-label="Application details">
    <header>
      <div><h3>{application.candidate.full_name || 'Unnamed candidate'}</h3><p>{application.current_stage.name}</p></div>
      <button type="button" className="secondary icon-button" aria-label="Close application details" onClick={onClose}><Icon name="close" /></button>
    </header>
    <div className="application-inspector-links">
      <Link to={'/candidates/' + application.candidate.id}>Open candidate profile</Link>
      {application.cv_document && <a href={'/api/documents/' + application.cv_document.id + '/original'}
        target="_blank" rel="noreferrer">Open {application.cv_document.filename}</a>}
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {!candidate && !error && <p role="status">Loading profile…</p>}
    {candidate && <div className="profile-view"><Fields value={candidate.profile || {}} /></div>}
  </aside>;
}
