import React, { useEffect, useState } from 'react';
import { api } from '../../shared/api/api';

export function auditAuthor(actor, kind) {
  return actor?.username || (kind === 'system' ? 'System' : 'Unknown author');
}

export default function ProfileHistory({ candidateId, version }) {
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setResult(null);
    api(`/candidates/${candidateId}/revisions`, { signal: controller.signal })
      .then(items => setResult({ items }))
      .catch(problem => {
        if (problem.name !== 'AbortError') setResult({ error: problem.message });
      });
    return () => controller.abort();
  }, [candidateId, open, version]);

  return <details className="detail-card profile-history" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Profile history</summary>
    {open && <>
      {!result && <p role="status">Loading profile history…</p>}
      {result?.error && <p role="alert" className="error">{result.error}</p>}
      {result?.items?.length === 0 && <p>No profile history recorded.</p>}
      {result?.items?.length > 0 && <ol>
        {result.items.map(item => <li key={item.id}>
          <strong>{auditAuthor(item.actor, item.actor_kind)}</strong>
          <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
        </li>)}
      </ol>}
    </>}
  </details>;
}
