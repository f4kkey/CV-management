import React from 'react';
import { Link, NavLink } from 'react-router-dom';
import Icon from './Icon';

export default function CandidateShell({ children }) {
  return <div className="app-shell">
    <aside className="sidebar">
      <Link className="brand" to="/"><span>CV</span><strong>CV Management</strong></Link>
      <nav aria-label="Main navigation">
        <span className="nav-label">Workspace</span>
        <NavLink className="nav-link" end to="/"><Icon name="overview" />Overview</NavLink>
        <NavLink className="nav-link" to="/pipeline"><Icon name="pipeline" />Pipeline</NavLink>
        <NavLink className="nav-link" to="/candidates"><Icon name="candidates" />Candidates</NavLink>
        <NavLink className="nav-link" to="/jobs"><Icon name="jobs" />Jobs</NavLink>
        <span className="nav-label nav-label-library">Documents</span>
        <NavLink className="nav-link" to="/cvs"><Icon name="library" />CV library</NavLink>
        <NavLink className="nav-link" to="/extract"><Icon name="upload" />Import CV</NavLink>
      </nav>
      <div className="sidebar-foot"><span>Recruiting workspace</span><small>Candidate and application management</small></div>
    </aside>
    <main className="app-main">{children}</main>
  </div>;
}
