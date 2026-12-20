import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../shared/api/api';
import StageSettings from './StageSettings';

export default function JobProcessSummary({ job }) {
  const [stages, setStages] = useState([]);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  async function loadStages() {
    setLoading(true);
    try {
      setStages(await api(`/jobs/${job.id}/stages`));
      setError('');
    } catch (problem) {
      setError(problem.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadStages(); }, [job.id]);

  return <section className="detail-card process-summary">
    <div className="card-heading process-summary-heading">
      <h2>Hiring process</h2>
      {['draft', 'open', 'paused'].includes(job.status) && <button className="secondary" type="button"
        onClick={() => setEditing(value => !value)}>{editing ? 'Done' : 'Configure stages'}</button>}
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="loading-row">Loading hiring stages…</div> : <>
      {editing ? <StageSettings job={job} stages={stages} busy={loading} onChanged={loadStages} onError={setError} />
        : <ol className="job-steps">{stages.map(stage => <li key={stage.id}>
            {job.status === 'draft' ? stage.name : <Link to={'/pipeline?' + new URLSearchParams({ job: job.id, stage: stage.id })}>{stage.name}</Link>}
          </li>)}</ol>}
    </>}
  </section>;
}
