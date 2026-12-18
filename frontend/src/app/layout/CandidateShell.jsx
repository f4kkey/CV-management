import React from 'react';
import { Link, NavLink } from 'react-router-dom';
import Icon from '../../shared/ui/Icon';
import { useWorkspaceSession } from '../auth/SessionWorkspace';

export default function CandidateShell({ children }) {
  const session = useWorkspaceSession();
  const manager = session?.user.role === 'hiring_manager';
  return <div className="app-shell">
    <aside className="sidebar">
      <Link className="brand" to={manager ? '/review' : '/'}><span>CV</span><strong>CV Management</strong></Link>
      <nav aria-label="Main navigation">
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
    <main className="app-main">
      {session?.signOutError && <div className="error" role="alert">{session.signOutError}</div>}
      {children}
    </main>
  </div>;
}
