import React, { useEffect, useState } from 'react';
import { api, jsonOptions } from '../../shared/api/api';

const usersPath = '/admin/users';

export default function HiringManagerAssignments({ jobId }) {
  const path = `/admin/jobs/${jobId}/hiring-managers`;
  const [managers, setManagers] = useState(null);
  const [selected, setSelected] = useState([]);
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([api(usersPath, options), api(path, options)]).then(([accounts, assignments]) => {
      setManagers(accounts.filter(account => account.role === 'hiring_manager' && account.active));
      setSelected(assignments.user_ids);
    }).catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); });
    return () => controller.abort();
  }, [path]);

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setFeedback('');
    try {
      const assignments = await api(path, jsonOptions('PUT', { user_ids: selected }));
      setSelected(assignments.user_ids);
      setChanged(false);
      setFeedback('Assignments saved.');
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return <form className="job-assignments" onSubmit={save}>
    <h2>Hiring managers</h2>
    {error && <p role="alert" className="error">{error}</p>}
    {feedback && <p role="status">{feedback}</p>}
    {!managers && !error && <p role="status">Loading assignments…</p>}
    {managers?.length === 0 && <p>Create an active hiring manager in Accounts to assign this job.</p>}
    {managers?.length > 0 && <>
      {managers.map(manager => <label key={manager.id} className="check-field">
        <input type="checkbox" checked={selected.includes(manager.id)} disabled={busy}
          onChange={event => {
            setSelected(event.target.checked ? [...selected, manager.id] : selected.filter(id => id !== manager.id));
            setChanged(true);
            setFeedback('');
          }} />
        {manager.username}
      </label>)}
      <button disabled={!changed || busy}>{busy ? 'Saving…' : 'Save assignments'}</button>
    </>}
  </form>;
}
