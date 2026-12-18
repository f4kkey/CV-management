import React, { createContext, useContext, useEffect, useState } from 'react';
import { api, jsonOptions, sessionExpiredEvent, setSessionToken } from '../../shared/api/api';

const SessionContext = createContext(null);

export function useWorkspaceSession() {
  return useContext(SessionContext);
}

export default function SessionWorkspace({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [notice, setNotice] = useState('');
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState('');

  function applySession(data) {
    setSessionToken(data?.csrf_token);
    setUser(data?.user || null);
  }

  useEffect(() => {
    const controller = new AbortController();
    api('/auth/me', { signal: controller.signal }).then(applySession).catch(problem => {
      if (problem.name !== 'AbortError' && problem.status !== 401) {
        setNotice('Could not check your session. You can try signing in.');
      }
    }).finally(() => { if (!controller.signal.aborted) setChecking(false); });

    function expire() {
      applySession(null);
      setNotice('Your session ended. Sign in to continue.');
    }
    window.addEventListener(sessionExpiredEvent, expire);
    return () => {
      controller.abort();
      window.removeEventListener(sessionExpiredEvent, expire);
    };
  }, []);

  async function login(username, password) {
    const data = await api('/auth/login', jsonOptions('POST', { username, password }));
    applySession(data);
    setNotice('');
    setSignOutError('');
  }

  async function logout() {
    setSigningOut(true);
    setSignOutError('');
    try {
      await api('/auth/logout', { method: 'POST' });
      applySession(null);
      setNotice('You have signed out.');
    } catch (problem) {
      if (problem.status === 401) {
        applySession(null);
        setNotice('Your session ended. Sign in to continue.');
      } else {
        setSignOutError(problem.message);
      }
    } finally {
      setSigningOut(false);
    }
  }

  if (checking) return <main className="login-screen"><p role="status">Checking your session…</p></main>;
  if (!user) return <LoginForm onLogin={login} notice={notice} />;
  return <SessionContext.Provider value={{ user, logout, signingOut, signOutError }}>
    {children}
  </SessionContext.Provider>;
}

function LoginForm({ onLogin, notice }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    setError('');
    setBusy(true);
    try {
      await onLogin(values.get('username'), values.get('password'));
    } catch (problem) {
      form.elements.password.value = '';
      setError(problem.message);
      form.elements.password.focus();
    } finally {
      setBusy(false);
    }
  }

  return <main className="login-screen">
    <section className="login-panel" aria-labelledby="login-title">
      <div className="brand"><span aria-hidden="true">CV</span><strong>CV Management</strong></div>
      <div>
        <h1 id="login-title">Sign in</h1>
        <p>Use your workspace account.</p>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <form onSubmit={submit} aria-busy={busy}>
        <label>Username<input name="username" autoComplete="username" autoCapitalize="none" maxLength={64} required /></label>
        <label>Password<input type="password" name="password" autoComplete="current-password" maxLength={256} required /></label>
        <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </section>
  </main>;
}
