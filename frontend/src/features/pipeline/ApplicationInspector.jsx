import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import OriginalCv from '../cv/preview/OriginalCv';
import { CandidateProfileView } from '../candidates/CandidateDetailPage';
import { useApiRead } from '../../shared/api/useApiRead';

const tabs = [['profile', 'Profile'], ['cv', 'CV'], ['activity', 'Activity']];

export default function ApplicationInspector({ application, actions, activity, error }) {
  const cv = application.cv_document;
  const person = application.candidate;
  const [tab, setTab] = useState(cv ? 'cv' : 'profile');
  const [readExtracted, setReadExtracted] = useState(false);
  const profile = useApiRead(tab === 'profile' || (tab === 'cv' && readExtracted)
    ? '/candidates/' + encodeURIComponent(person.id) : null);
  const cvProfile = profile?.data?.documents?.find(document => document.id === cv?.id)?.profile;
  const context = [application.source, application.applied_at && new Date(application.applied_at).toLocaleDateString()]
    .filter(Boolean).join(' · ');

  return <aside className="application-inspector" aria-label="Application details">
    <header>
      <div>
        <h3>{person.full_name || person.primary_email || 'Unnamed candidate'}</h3>
        <p>{[person.current_position, person.location, application.status !== 'active' && application.status].filter(Boolean).join(' · ')}</p>
      </div>
      {actions}
    </header>
    {error && <p role="alert" className="error">{error}</p>}
    <nav className="workspace-tabs" aria-label="Application sections">
      {tabs.map(([id, title]) => <button key={id} type="button" aria-pressed={tab === id} onClick={() => setTab(id)}>{title}</button>)}
    </nav>
    {tab === 'cv' && (cv
      ? <>
        <OriginalCv filename={cv.filename} source={'/api/documents/' + encodeURIComponent(cv.id) + '/original'} />
        <details open={readExtracted} onToggle={event => setReadExtracted(event.currentTarget.open)} className="library-technical">
          <summary>Extracted details</summary>
          {!profile && <p role="status">Loading extracted details…</p>}
          {profile?.error && <p className="error" role="alert">{profile.error.message}</p>}
          {profile?.data && (cvProfile ? <CandidateProfileView profile={cvProfile} candidate={{}} />
            : <p>No extracted details for this CV.</p>)}
        </details>
      </>
      : <p>No CV attached to this application.</p>)}
    {tab === 'activity' && activity}
    {tab === 'profile' && <>
      <div className="application-inspector-links">
        {person.primary_email && person.full_name && <a href={'mailto:' + person.primary_email}>{person.primary_email}</a>}
        <Link to={'/candidates/' + person.id}>Open candidate profile</Link>
      </div>
      {context && <p className="stage-meta">{context}</p>}
      {application.status !== 'active' && <p className="stage-meta">Last step: {application.current_stage.name}
        {application.disposition_reason?.name && ' · ' + application.disposition_reason.name}</p>}
      {profile?.error && <p className="error" role="alert">{profile.error.message}</p>}
      {!profile && <p role="status">Loading profile…</p>}
      {profile?.data && <CandidateProfileView profile={profile.data.profile} candidate={{ ...profile.data, primary_phone: null }} />}
    </>}
  </aside>;
}
