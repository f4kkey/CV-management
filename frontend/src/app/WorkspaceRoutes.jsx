import React from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useWorkspaceSession } from './auth/SessionWorkspace';
import OverviewPage from '../features/overview/OverviewPage';
import PipelinePage from '../features/pipeline/PipelinePage';
import AddCandidatesPage from '../features/pipeline/AddCandidatesPage';
import CandidateListPage from '../features/candidates/CandidateListPage';
import CandidateDetailPage from '../features/candidates/CandidateDetailPage';
import JobListPage from '../features/jobs/JobListPage';
import JobCreatePage from '../features/jobs/JobCreatePage';
import JobDetailPage from '../features/jobs/JobDetailPage';
import CvLibraryPage from '../features/cv/library/CvLibraryPage';
import CvImportPage from '../features/cv/import/CvImportPage';
import AccountManagement from '../features/accounts/AccountManagement';
import HiringReview from '../features/review/HiringReview';

export default function WorkspaceRoutes() {
  const { user } = useWorkspaceSession();
  if (user.role === 'hiring_manager') return <Routes>
    <Route path="/review" element={<HiringReview />} />
    <Route path="/review/:jobId" element={<HiringReview />} />
    <Route path="*" element={<Navigate replace to="/review" />} />
  </Routes>;
  return <Routes>
    <Route path="/" element={<OverviewPage />} />
    <Route path="/pipeline" element={<PipelinePage />} />
    <Route path="/candidates" element={<CandidateListPage />} />
    <Route path="/candidates/:candidateId" element={<CandidateDetailPage />} />
    <Route path="/jobs" element={<JobListPage />} />
    <Route path="/jobs/new" element={<JobCreatePage />} />
  <Route path="/jobs/:jobId/candidates/add" element={<AddCandidatesPage />} />
    <Route path="/jobs/:jobId" element={<JobDetailPage />} />
    <Route path="/cvs" element={<CvLibraryPage />} />
    <Route path="/extract" element={<CvImportPage />} />
    <Route path="/accounts" element={user.role === 'administrator' ? <AccountManagement /> : <Navigate replace to="/" />} />
    <Route path="*" element={<Navigate replace to="/" />} />
  </Routes>;
}
