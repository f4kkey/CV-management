import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, jsonOptions } from './api';
import CandidateShell from './CandidateShell';
import Icon from './Icon';

function CandidateRow({ candidate }) {
  const name = candidate.full_name || 'Unnamed candidate';
  return <Link className="candidate-row" to={`/candidates/${candidate.id}`}>
    <span className="avatar">{name.slice(0, 1).toUpperCase()}</span>
    <span className="candidate-primary"><strong>{name}</strong><small>{candidate.current_position || 'Position not provided'}</small></span>
    <span className="candidate-contact"><strong>{candidate.location || 'Location not provided'}</strong><small>{candidate.primary_email || candidate.primary_phone || 'No contact information'}</small></span>
    <span className="candidate-skill-list">{candidate.skills.slice(0, 3).map(skill => <i key={skill}>{skill}</i>)}{!candidate.skills.length && <small>No skills listed</small>}</span>
    <span className="application-cell"><strong>{candidate.active_application_count || 0}</strong><small>{candidate.application_count === 1 ? '1 application' : `${candidate.application_count || 0} applications`}</small></span>
    <span className="tag-stack">{candidate.tags.slice(0, 2).map(tag => <i key={tag}>{tag}</i>)}{candidate.tags.length > 2 && <small>+{candidate.tags.length - 2}</small>}</span>
    <span className="candidate-document-count"><strong>{candidate.document_count}</strong><small>CVs</small></span>
    <Icon name="arrow" size={16} />
  </Link>;
}

export default function CandidateListPage() {
  const [query, setQuery] = useState('');
  const [skill, setSkill] = useState('');
  const [location, setLocation] = useState('');
  const [tag, setTag] = useState('');
  const [sort, setSort] = useState('updated_at');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0 });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ archived: 'false', page: String(page), page_size: '25', sort });
      if (query.trim()) params.set('q', query.trim());
      if (skill.trim()) params.set('skill', skill.trim());
      if (location.trim()) params.set('location', location.trim());
      if (tag.trim()) params.set('tag', tag.trim());
      setLoading(true);
      api(`/candidates?${params}`, { signal: controller.signal }).then(value => { setData(value); setError(''); })
        .catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); })
        .finally(() => setLoading(false));
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, skill, location, tag, sort, page]);

  async function createCandidate() {
    try {
      const candidate = await api('/candidates', jsonOptions('POST', { profile: {} }));
      navigate(`/candidates/${candidate.id}`);
    } catch (problem) { setError(problem.message); }
  }

  function clearFilters() {
    setQuery(''); setSkill(''); setLocation(''); setTag(''); setSort('updated_at'); setPage(1);
  }

  const filtered = Boolean(query || skill || location || tag || sort !== 'updated_at');
  return <CandidateShell>
    <header className="page-header">
      <div><h1>Candidates</h1><p>People, contact details, CV versions, and active job applications.</p></div>
      <div className="page-actions"><button className="secondary" onClick={createCandidate}>Create manually</button><Link className="button" to="/extract"><Icon name="upload" />Import CV</Link></div>
    </header>
    <section className="filter-bar" aria-label="Candidate filters">
      <label className="search-control"><Icon name="search" /><span className="sr-only">Search candidates</span><input placeholder="Search name, contact or position" value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} /></label>
      <label><span>Skill</span><input placeholder="Any skill" value={skill} onChange={event => { setSkill(event.target.value); setPage(1); }} /></label>
      <label><span>Location</span><input placeholder="Any location" value={location} onChange={event => { setLocation(event.target.value); setPage(1); }} /></label>
      <label><span>Tag</span><input placeholder="Any tag" value={tag} onChange={event => { setTag(event.target.value); setPage(1); }} /></label>
      <label><span>Sort</span><select value={sort} onChange={event => setSort(event.target.value)}><option value="updated_at">Recently updated</option><option value="created_at">Recently created</option><option value="full_name">Name</option><option value="current_position">Position</option></select></label>
      {filtered && <button className="filter-clear" onClick={clearFilters}>Clear</button>}
    </section>
    <div className="list-summary"><strong>{data.total}</strong> candidate{data.total === 1 ? '' : 's'}{filtered && <span> matching the current filters</span>}</div>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="candidate-table">
      <div className="candidate-head"><span /><span>Candidate</span><span>Contact</span><span>Skills</span><span>Active</span><span>Tags</span><span>CVs</span><span /></div>
      {data.items.map(candidate => <CandidateRow candidate={candidate} key={candidate.id} />)}
      {!loading && !data.items.length && <div className="page-empty table-empty"><Icon name="candidates" size={30} /><h2>{filtered ? 'No matching candidates' : 'No candidates yet'}</h2><p>{filtered ? 'Change or clear the filters to broaden the list.' : 'Import a CV to create the first candidate profile.'}</p>{filtered ? <button className="secondary" onClick={clearFilters}>Clear filters</button> : <Link className="button" to="/extract">Import CV</Link>}</div>}
      {loading && <div className="loading-row">Loading candidates…</div>}
    </section>
    <div className="pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * 25 >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div>
  </CandidateShell>;
}
