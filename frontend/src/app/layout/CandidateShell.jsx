import React, { useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import Icon from '../../shared/ui/Icon';
import { useWorkspaceSession } from '../auth/SessionWorkspace';

export default function CandidateShell({ children }) {
  const session = useWorkspaceSession();
  const location = useLocation();
  const [navigationOpen, setNavigationOpen] = useState(false);
  const manager = session?.user.role === 'hiring_manager';
  useEffect(() => setNavigationOpen(false), [location.pathname]);
  useEffect(() => {
    if (!navigationOpen) return;
    const close = event => { if (event.key === 'Escape') setNavigationOpen(false); };
    document.addEventListener('keydown', close);
    return () => document.removeEventListener('keydown', close);
  }, [navigationOpen]);
  return <div className="app-shell">
    <header className="mobile-shell-bar">
      <Link className="mobile-brand" to={manager ? '/review' : '/'}><span>CV</span><strong>CV Management</strong></Link>
      <button className="mobile-menu-button" type="button" aria-controls="workspace-navigation" aria-expanded={navigationOpen}
        aria-label={navigationOpen ? 'Close navigation' : 'Open navigation'} onClick={() => setNavigationOpen(value => !value)}>
        <Icon name={navigationOpen ? 'close' : 'menu'} size={21} />
      </button>
    </header>
    <aside id="workspace-navigation" className={'sidebar' + (navigationOpen ? ' sidebar-open' : '')}>
      <Link className="brand" to={manager ? '/review' : '/'}><span>CV</span><strong>CV Management</strong></Link>
      <nav aria-label="Main navigation" onClick={() => setNavigationOpen(false)}>
        {manager ? <NavLink className="nav-link" to="/review"><Icon name="jobs" />Assigned jobs</NavLink> : <>
        <span className="nav-label">Workspace</span>
        <NavLink className="nav-link" end to="/"><Icon name="overview" />Overview</NavLink>
        <NavLink className="nav-link" to="/pipeline"><Icon name="pipeline" />Pipeline</NavLink>
        <NavLink className="nav-link" to="/candidates"><Icon name="candidates" />Candidates</NavLink>
        <NavLink className="nav-link" to="/jobs"><Icon name="jobs" />Jobs</NavLink>
        <span className="nav-label nav-label-library">Documents</span>
        <NavLink className="nav-link" to="/cvs"><Icon name="library" />CV library</NavLink>
        <NavLink className="nav-link" to="/extract"><Icon name="upload" />Import CV</NavLink>
        {session?.user.role === 'administrator' &&
          <NavLink className="nav-link" to="/accounts"><Icon name="candidates" />Accounts</NavLink>}
        </>}
      </nav>
      {session && <div className="sidebar-session">
        <span title={session.user.username}>{session.user.username}</span>
        <button className="secondary" type="button" onClick={session.logout} disabled={session.signingOut}>{session.signingOut ? 'Signing out…' : 'Sign out'}</button>
      </div>}
    </aside>
    {navigationOpen && <button className="mobile-nav-backdrop" type="button" aria-label="Close navigation" onClick={() => setNavigationOpen(false)} />}
    <main className="app-main">
      {session?.signOutError && <div className="error" role="alert">{session.signOutError}</div>}
      {children}
    </main>
  </div>;
}
