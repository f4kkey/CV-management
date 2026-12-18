import React from 'react';
import { BrowserRouter } from 'react-router-dom';
import SessionWorkspace from './auth/SessionWorkspace';
import WorkspaceRoutes from './WorkspaceRoutes';

export default function App() {
  return <BrowserRouter><SessionWorkspace><WorkspaceRoutes /></SessionWorkspace></BrowserRouter>;
}
