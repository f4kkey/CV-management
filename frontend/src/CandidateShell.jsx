import React from 'react';
import { Link, NavLink } from 'react-router-dom';

export default function CandidateShell({ children }) {
  return <div className="app-shell">
    <aside className="sidebar">
      <Link className="brand" to="/candidates"><span>CV</span><strong>CV Management</strong></Link>
      <nav aria-label="Main navigation">
        <NavLink className="nav-link" to="/candidates"><span>C</span>Candidates</NavLink>
        <NavLink className="nav-link" to="/jobs"><span>J</span>Jobs</NavLink>
        <NavLink className="nav-link" to="/extract"><span>+</span>Extraction</NavLink>
      </nav>
      <div className="sidebar-note"><strong>Candidate workspace</strong><span>Review profiles, CV versions, notes and tags.</span></div>
    </aside>
    <main>{children}</main>
  </div>;
}
