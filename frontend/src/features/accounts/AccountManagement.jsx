import React, { useEffect, useState } from 'react';
import CandidateShell from '../../app/layout/CandidateShell';
import { api, jsonOptions } from '../../shared/api/api';
import { useWorkspaceSession } from '../../app/auth/SessionWorkspace';

const usersPath = '/admin/users';
const roles = {
  recruiter: 'Recruiter',
  hiring_manager: 'Hiring manager',
  administrator: 'Administrator',
};

function RoleSelect({ initialRole }) {
  return <select id="account-role" name="role" defaultValue={initialRole}>
    {Object.entries(roles).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
  </select>;
}

export default function AccountManagement() {
  const { user } = useWorkspaceSession();
  const [accounts, setAccounts] = useState(null);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    api(usersPath, { signal: controller.signal }).then(setAccounts).catch(problem => {
      if (problem.name !== 'AbortError') setError(problem.message);
    });
    return () => controller.abort();
  }, []);

  async function save(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const creating = editing === 'new';
    const payload = creating
      ? { username: values.get('username'), password: values.get('password'), role: values.get('role') }
      : { role: values.get('role'), active: values.get('status') === 'active' };
    setBusy(true);
    setError('');
    setFeedback('');
    try {
      const path = creating ? usersPath : `${usersPath}/${editing.id}`;
      const saved = await api(path, jsonOptions(creating ? 'POST' : 'PUT', payload));
      if (saved.id === user.id && (!saved.active || saved.role !== user.role)) {
        window.location.reload();
        return;
      }
      setAccounts(previous => [...previous.filter(account => account.id !== saved.id), saved]
        .sort((left, right) => left.username.localeCompare(right.username)));
      setEditing(null);
      setFeedback(creating ? 'Account created.' : 'Account updated.');
    } catch (problem) {
      setError(problem.message);
    } finally {
      if (creating) form.elements.password.value = '';
      setBusy(false);
    }
  }

  const creating = editing === 'new';
  return <CandidateShell>
    <header className="page-header"><h1>Accounts</h1>
      <button type="button" disabled={!accounts || !!editing} onClick={() => { setFeedback(''); setEditing('new'); }}>Add account</button>
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {feedback && <p className="success" role="status">{feedback}</p>}
    {!accounts && !error && <p role="status" className="loading-line">Loading accounts…</p>}
    {editing && <form key={creating ? 'new' : editing.id} className="detail-card account-editor" onSubmit={save}>
      <h2>{creating ? 'New account' : `Edit ${editing.username}`}</h2>
      <div className="form-grid">
        {creating && <>
          <label>Username<input name="username" autoComplete="off" minLength={3} maxLength={64} required /></label>
          <label>Password<input name="password" type="password" autoComplete="new-password" minLength={15} maxLength={256} required /><small>At least 15 characters.</small></label>
        </>}
        <div className="account-field"><label htmlFor="account-role">Role</label><RoleSelect initialRole={creating ? 'recruiter' : editing.role} /></div>
        {!creating && <div className="account-field"><label htmlFor="account-status">Status</label><select id="account-status" name="status" defaultValue={editing.active ? 'active' : 'inactive'}>
          <option value="active">Active</option><option value="inactive">Inactive</option>
        </select></div>}
      </div>
      <div className="editor-actions">
        <button type="button" className="secondary" disabled={busy} onClick={() => { setEditing(null); setError(''); }}>Cancel</button>
        <button disabled={busy}>{busy ? 'Saving…' : creating ? 'Create account' : 'Save account'}</button>
      </div>
    </form>}
    {accounts && <section className="detail-card permissions-table" aria-label="Workspace accounts">
      <table>
        <thead><tr><th scope="col">Username</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">Action</th></tr></thead>
        <tbody>{accounts.map(account => <tr key={account.id}>
          <th scope="row">{account.username}{account.id === user.id && <small> (you)</small>}</th>
          <td>{roles[account.role]}</td><td>{account.active ? 'Active' : 'Inactive'}</td>
          <td><button className="text-button" type="button" aria-label={`Edit ${account.username}`} disabled={!!editing}
            onClick={() => { setFeedback(''); setEditing(account); }}>Edit</button></td>
        </tr>)}</tbody>
      </table>
    </section>}
  </CandidateShell>;
}
