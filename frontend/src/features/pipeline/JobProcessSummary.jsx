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
      <div><h2>Hiring process</h2><p>These stages define how applications move through this job.</p></div>
      <div><button className="secondary" type="button" onClick={() => setEditing(value => !value)}>{editing ? 'Done' : 'Configure stages'}</button><Link className="button" to={`/pipeline?job=${job.id}`}>Open pipeline</Link></div>
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="loading-row">Loading hiring stages…</div> : <>
      <div className="process-stage-list">
        {stages.map((stage, index) => <React.Fragment key={stage.id}>
          <article><span>{index + 1}</span><div><strong>{stage.name}</strong><small>{stage.is_initial ? 'Entry stage' : stage.kind === 'offer' ? 'Offer stage' : 'Active stage'}</small></div><b>{stage.application_count}</b></article>
          {index < stages.length - 1 && <i className="process-connector" aria-hidden="true" />}
        </React.Fragment>)}
      </div>
      <div className="process-summary-stats"><span><strong>{job.active_application_count}</strong> active applications</span><span><strong>{job.hired_count}</strong> hired</span><span><strong>{stages.length}</strong> stages</span></div>
      {editing && <StageSettings job={job} stages={stages} busy={loading} onChanged={loadStages} onError={setError} />}
    </>}
  </section>;
}
