import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, jsonOptions } from './api';
import CandidateShell from './CandidateShell';

function CandidateRow({ candidate }) {
  return <Link className="candidate-row" to={`/candidates/${candidate.id}`}>
    <span className="avatar">{(candidate.full_name || '?').slice(0, 1).toUpperCase()}</span>
    <span className="candidate-primary"><strong>{candidate.full_name || 'Unnamed candidate'}</strong><small>{candidate.current_position || 'Position not provided'}</small></span>
    <span>{candidate.location || '-'}</span>
    <span>{candidate.skills.slice(0, 3).join(', ') || '-'}</span>
    <span className="tag-stack">{candidate.tags.map(tag => <i key={tag}>{tag}</i>)}</span>
    <span>{candidate.document_count}</span>
  </Link>;
}

export default function CandidateListPage() {
  const [query, setQuery] = useState('');
  const [skill, setSkill] = useState('');
  const [location, setLocation] = useState('');
  const [tag, setTag] = useState('');
  const [archived, setArchived] = useState(false);
  const [sort, setSort] = useState('updated_at');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0 });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ archived: String(archived), page: String(page), page_size: '25', sort });
      if (query.trim()) params.set('q', query.trim());
      if (skill.trim()) params.set('skill', skill.trim());
      if (location.trim()) params.set('location', location.trim());
      if (tag.trim()) params.set('tag', tag.trim());
      setLoading(true);
      api(`/candidates?${params}`, { signal: controller.signal }).then(setData)
        .catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); })
        .finally(() => setLoading(false));
    }, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query, skill, location, tag, archived, sort, page]);

  async function createCandidate() {
    try {
      const candidate = await api('/candidates', jsonOptions('POST', { profile: {} }));
      navigate(`/candidates/${candidate.id}`);
    } catch (problem) { setError(problem.message); }
  }

  function clearFilters() {
    setQuery(''); setSkill(''); setLocation(''); setTag(''); setArchived(false); setSort('updated_at'); setPage(1);
  }

  return <CandidateShell>
    <div className="page-heading"><div><span className="eyebrow">CANDIDATE MANAGEMENT</span><h1>Candidates</h1><p>Search, review and maintain one profile across every CV version.</p></div><div className="heading-actions"><button className="secondary" onClick={createCandidate}>Create manually</button><Link className="button-link" to="/extract">+ Upload CV</Link></div></div>
    <section className="candidate-toolbar">
      <input aria-label="Search candidates" placeholder="Search name, contact or position..." value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} />
      <input aria-label="Filter by skill" placeholder="Skill" value={skill} onChange={event => { setSkill(event.target.value); setPage(1); }} />
      <input aria-label="Filter by location" placeholder="Location" value={location} onChange={event => { setLocation(event.target.value); setPage(1); }} />
      <input aria-label="Filter by tag" placeholder="Tag" value={tag} onChange={event => { setTag(event.target.value); setPage(1); }} />
      <select aria-label="Sort candidates" value={sort} onChange={event => setSort(event.target.value)}><option value="updated_at">Recently updated</option><option value="created_at">Recently created</option><option value="full_name">Name</option><option value="current_position">Position</option></select>
      <label><input type="checkbox" checked={archived} onChange={event => { setArchived(event.target.checked); setPage(1); }} /> Archived</label>
      <button className="text-button" onClick={clearFilters}>Clear</button>
      <span>{data.total} candidate{data.total === 1 ? '' : 's'}</span>
    </section>
    {error && <div className="error" role="alert">{error}</div>}
    <section className="candidate-table">
      <div className="candidate-head"><span /><span>Candidate</span><span>Location</span><span>Skills</span><span>Tags</span><span>CVs</span></div>
      {data.items.map(candidate => <CandidateRow candidate={candidate} key={candidate.id} />)}
      {!loading && !data.items.length && <div className="library-empty"><h2>No candidates found</h2><p>Upload a CV or change the search filters.</p><Link className="button-link" to="/extract">Upload a CV</Link></div>}
      {loading && <div className="loading-line">Loading candidates…</div>}
    </section>
    <div className="pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * 25 >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div>
  </CandidateShell>;
}
